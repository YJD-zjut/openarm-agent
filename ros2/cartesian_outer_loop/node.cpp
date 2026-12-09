#include "core.hpp"
#include "shared_clock.hpp"
#include "j4_start_ff.hpp"
#include "j4_hold_outer.hpp"
#include <csignal>
static volatile std::sig_atomic_t stop_signal=0;
static void request_signal_stop(int){stop_signal=1;}
#include <rclcpp/rclcpp.hpp>
#include <sensor_msgs/msg/joint_state.hpp>
#include <std_msgs/msg/float64_multi_array.hpp>
#include <fstream>
#include <sstream>
#include <chrono>
#include <deque>
#include <mutex>
#include <iomanip>
using Clock=std::chrono::steady_clock;
struct Row{double t;cart::Q q;};
class Node:public rclcpp::Node {
 std::unique_ptr<cart::Model> model;cart::Loop loop;std::vector<Row> rows;
 cart::Q q,dq;bool received=false,execute=false,closed=false,started=false,ended=false;
 Clock::time_point last_state,start,last_tick,guard_received,waiting=Clock::now();double extra_hold;
 // Ingress callbacks never run IK, logging or graph queries. The control timer
 // consumes one coherent sample; neither callback writes control-loop state.
 std::mutex ingress_mutex;
 struct Ingress { cart::Q q,dq,wire;int64_t stamp=0;Clock::time_point state_time{},guard_time{};bool received=false,guard_ok=false;uint64_t accepted=0,rejected=0; } ingress;
 rclcpp::CallbackGroup::SharedPtr feedback_group;
 std::string failure_path;
 double previous_tick_runtime_s=0.;
 bool guard_ok=false;cart::Q wire_ref;std::vector<double> expected_actual,expected_reference;
 rclcpp::Subscription<std_msgs::msg::Float64MultiArray>::SharedPtr guard_sub;
 rclcpp::Subscription<sensor_msgs::msg::JointState>::SharedPtr sub;
 rclcpp::Publisher<std_msgs::msg::Float64MultiArray>::SharedPtr pub;
 rclcpp::TimerBase::SharedPtr timer;std::ofstream log;
 std::string topic;
 cart::J4StartFF j4ff;bool j4ff_enabled=false,stopping=false;double previous_ref4=0.;Clock::time_point stop_started;
 std::unique_ptr<cart::J4HoldOuter> j4hold;bool j4hold_enabled=false;std::vector<double> j4hold_windows;
 std::unique_ptr<cart::J4CorrectionWithdrawal> j4withdraw;bool j4withdraw_enabled=false,j4withdraw_applied=false;int last_withdraw_interval=-1;
 double j4initial_withdraw_start=-1.;
 std::vector<double> freeze_correction_windows;
 struct HoldSample { double t; Eigen::Vector3d actual; };
 std::deque<HoldSample> return_hold_window;
 double return_gate_s=-1.;
 std::vector<double> actual_base_z_floor_m;
 std::vector<double> actual_base_xyz_floor_m;
 bool return_gate_passed=false;
 double return_orientation_ok_since=-1.;
 double terminal_settle_after_s=-1.,terminal_position_tolerance_m=.003,terminal_orientation_tolerance_rad=.017453292519943295;
 struct TerminalSample { double t;Eigen::Vector3d actual;bool within; };
 std::deque<TerminalSample> terminal_samples;
 std::string completion_path;
 bool seed_first_command=false,shared_clock_enabled=false;cart::SharedClock shared_clock;cart::Q preview_wire=cart::Q::Zero();
 rclcpp::Publisher<std_msgs::msg::Float64MultiArray>::SharedPtr ff_pub;
 void publish_ff(double value){if(ff_pub){std_msgs::msg::Float64MultiArray m;m.data={value};ff_pub->publish(m);}}
 void begin_stop(const std::string& why){if(stopping)return;stopping=true;stop_started=Clock::now();j4ff.cancel();publish_ff(0.);if(!why.empty()){
   failed=true;
   std::lock_guard<std::mutex> lock(ingress_mutex);
   std::ofstream diagnostic(failure_path);diagnostic.precision(17);
   diagnostic<<"{\"failure_type\":"<<std::quoted(why=="Feedback older than 100ms"?"feedback_stale":"controller_stopped")
    <<",\"error\":"<<std::quoted(why)<<",\"feedback_received\":"<<(received?"true":"false")
    <<",\"feedback_age_s\":"<<(received?std::chrono::duration<double>(stop_started-last_state).count():-1.)
    <<",\"latest_ingress_age_s\":"<<(ingress.received?std::chrono::duration<double>(stop_started-ingress.state_time).count():-1.)
    <<",\"source_stamp_ns\":"<<stamp<<",\"accepted_messages\":"<<ingress.accepted<<",\"rejected_messages\":"<<ingress.rejected
    <<",\"previous_tick_runtime_s\":"<<previous_tick_runtime_s<<",\"control_started\":"<<(started?"true":"false")<<"}";
   RCLCPP_ERROR(get_logger(),"Stopped positions: %s; removing additional J4 FF, native gravity/position retained.",why.c_str());}log.flush();}
 public:bool failed=false;
 Node():rclcpp::Node("cartesian_position_outer_loop"){
  auto side=declare_parameter<std::string>("side","right");if(side!="right"&&side!="left")throw std::runtime_error("side must be left or right");
  model=std::make_unique<cart::Model>(declare_parameter<std::string>("urdf","generated/v10_bimanual_stock_gravity.urdf"),side);
  auto mode=declare_parameter<std::string>("mode","open");if(mode!="open"&&mode!="closed")throw std::runtime_error("mode must be open/closed");closed=mode=="closed";
  execute=declare_parameter<bool>("execute",false);
  actual_base_z_floor_m=declare_parameter<std::vector<double>>("actual_base_z_floor_m",std::vector<double>{});
  if(actual_base_z_floor_m.size()>1||(!actual_base_z_floor_m.empty()&&!std::isfinite(actual_base_z_floor_m.front())))
   throw std::runtime_error("actual_base_z_floor_m requires zero or one finite height");
  actual_base_xyz_floor_m=declare_parameter<std::vector<double>>("actual_base_xyz_floor_m",std::vector<double>{});
  if(!actual_base_xyz_floor_m.empty()){
   if(actual_base_xyz_floor_m.size()!=3)
    throw std::runtime_error("actual_base_xyz_floor_m requires three coordinates");
   for(double floor:actual_base_xyz_floor_m)
    if(!std::isfinite(floor))throw std::runtime_error("actual_base_xyz_floor_m requires finite coordinates");
  }
  freeze_correction_windows=declare_parameter<std::vector<double>>("freeze_correction_windows",std::vector<double>{});
  if(freeze_correction_windows.size()%2)throw std::runtime_error("Freeze windows require start/end pairs");
  for(size_t i=0;i<freeze_correction_windows.size();i+=2){
   double start=freeze_correction_windows[i],end=freeze_correction_windows[i+1];
   if(!std::isfinite(start)||!std::isfinite(end)||start<0||end<=start||(i&&start<freeze_correction_windows[i-1]))
    throw std::runtime_error("Invalid freeze correction window");
  }
  seed_first_command=declare_parameter<bool>("seed_first_command",false);
  expected_actual=declare_parameter<std::vector<double>>("expected_initial_actual",std::vector<double>{});
  expected_reference=declare_parameter<std::vector<double>>("expected_retained_reference",std::vector<double>{});
  if(execute&&(expected_actual.size()!=7||expected_reference.size()!=7))throw std::runtime_error("Hardware run requires fresh initial actual/retained reference binding");
  extra_hold=declare_parameter<double>("hold_seconds",12.);
  cart::Config c;c.deadband=declare_parameter<double>("deadband_mm",1.)/1000;c.rate=declare_parameter<double>("correction_rate_rad_s",.02);c.cap=declare_parameter<double>("max_correction_rad",.08);c.damping=declare_parameter<double>("velocity_damping_s",.06);c.lambda=declare_parameter<double>("dls_lambda",.02);c.alpha=declare_parameter<double>("velocity_filter_alpha",.3);
  auto limiter=declare_parameter<std::string>("correction_limiter","legacy_component");
  if(limiter!="legacy_component"&&limiter!="uniform_headroom")throw std::runtime_error("Unknown correction_limiter");
  c.uniform_scaling=limiter=="uniform_headroom";
  const auto task=declare_parameter<std::string>("task_space","xyz");
  if(task!="xyz"&&task!="pose6d")throw std::runtime_error("Unknown task_space");
  c.pose6d=task=="pose6d";
  c.rotation_length=declare_parameter<double>("rotation_length_m",.08);
  c.rotation_deadband=declare_parameter<double>("rotation_deadband_rad",.03490658503988659);
  loop=cart::Loop(c);
  auto correction_seed=declare_parameter<std::vector<double>>("initial_correction_rad",std::vector<double>(7,0.));
  auto velocity_seed=declare_parameter<std::vector<double>>("initial_filtered_velocity_rad_s",std::vector<double>(7,0.));
  if(correction_seed.size()!=7||velocity_seed.size()!=7)throw std::runtime_error("Resume seeds must contain seven values");
  cart::Q seed_correction,seed_velocity;for(int i=0;i<7;++i){seed_correction[i]=correction_seed[i];seed_velocity[i]=velocity_seed[i];}
  if(!closed&&(seed_correction.norm()!=0||seed_velocity.norm()!=0))throw std::runtime_error("Open mode requires zero outer-loop state");
  loop.seed(seed_correction,seed_velocity);
  j4ff_enabled=declare_parameter<bool>("j4_start_ff_enabled",false);
  if(j4ff_enabled&&side!="right")throw std::runtime_error("J4 candidate is right-only");
  j4hold_enabled=declare_parameter<bool>("j4_hold_outer_enabled",false);
  double j4hold_seed=declare_parameter<double>("j4_hold_initial_correction_rad",0.);
  j4hold_windows=declare_parameter<std::vector<double>>("j4_hold_windows_s",std::vector<double>{});
  if(j4hold_enabled&&(side!="right"||closed||j4ff_enabled))throw std::runtime_error("J4 hold loop requires right open mode with startup FF OFF; do not stack Cartesian integrators");
  if(!j4hold_enabled&&j4hold_seed!=0.)throw std::runtime_error("Nonzero J4 correction cannot be silently disabled");
  if(j4hold_windows.size()%2|| (j4hold_enabled&&j4hold_windows.empty()))throw std::runtime_error("J4 hold windows require start/end pairs");
  for(size_t i=0;i<j4hold_windows.size();i+=2)if(!std::isfinite(j4hold_windows[i])||!std::isfinite(j4hold_windows[i+1])||j4hold_windows[i]<0||j4hold_windows[i+1]<=j4hold_windows[i]||(i&&j4hold_windows[i]<j4hold_windows[i-1]))throw std::runtime_error("Invalid J4 hold schedule");
  j4hold=std::make_unique<cart::J4HoldOuter>(c.rate,c.cap,c.deadband,j4hold_seed);
  j4withdraw_enabled=declare_parameter<bool>("j4_return_withdraw_enabled",false);
  if(j4withdraw_enabled&&!j4hold_enabled)throw std::runtime_error("Withdrawal requires the J4 hold outer loop");
  j4initial_withdraw_start=declare_parameter<double>("j4_initial_withdraw_start_s",-1.);
  if(!std::isfinite(j4initial_withdraw_start)||(j4initial_withdraw_start<0&&j4initial_withdraw_start!=-1.)||(j4initial_withdraw_start>=0&&(!j4withdraw_enabled||j4hold_windows.empty()||j4initial_withdraw_start>=j4hold_windows.front())))throw std::runtime_error("Invalid initial J4 motion withdrawal window");
  j4withdraw=std::make_unique<cart::J4CorrectionWithdrawal>(c.rate);
  auto gravity=declare_parameter<std::string>("gravity_source","existing");if(gravity!="existing"&&gravity!="none")throw std::runtime_error("Gravity ownership must be existing or none; no torque publisher in this module");
  if(extra_hold<0||!std::isfinite(extra_hold))throw std::runtime_error("Invalid hold duration");
  std::ifstream in(declare_parameter<std::string>("reference_csv",""));std::string line;std::getline(in,line);
  if(line!="time_s,q1,q2,q3,q4,q5,q6,q7")throw std::runtime_error("Reference CSV header mismatch");
  while(std::getline(in,line)){std::replace(line.begin(),line.end(),',',' ');std::istringstream s(line);Row r;if(!(s>>r.t))throw std::runtime_error("Bad timestamp");for(int i=0;i<7;++i)if(!(s>>r.q[i]))throw std::runtime_error("Bad reference row");if(!std::isfinite(r.t)||!r.q.allFinite()||!((r.q.array()>=model->low.array())&&(r.q.array()<=model->high.array())).all()||(!rows.empty()&&r.t<=rows.back().t))throw std::runtime_error("Reference time/limits invalid");rows.push_back(r);}
  if(rows.size()<2||std::abs(rows.front().t)>1e-9)throw std::runtime_error("Reference must start at time zero");
  shared_clock_enabled=declare_parameter<bool>("shared_clock_enabled",false);
  auto segments=declare_parameter<std::vector<double>>("shared_clock_segments",std::vector<double>{});
  if(shared_clock_enabled){
   if(!closed||j4hold_enabled||j4ff_enabled||segments.empty()||segments.size()%3)throw std::runtime_error("Shared clock requires Cartesian-only mode and reviewed segment triples");
   shared_clock.initial=rows.front().q;
   double last=0.;
   for(size_t i=0;i<segments.size();i+=3){
    double a=segments[i],b=segments[i+1],g=segments[i+2];
    if(!std::isfinite(a)||!std::isfinite(b)||a<last||b<=a||b>rows.back().t||(g!=0.&&g!=1.))throw std::runtime_error("Invalid shared clock segment");
    shared_clock.motions.push_back({a,b,reference(a),reference(b),g==1.});last=b;
   }
   for(const auto& r:rows)if((shared_clock.sample(r.t)-r.q).cwiseAbs().maxCoeff()>1e-9)throw std::runtime_error("Shared clock analytical path does not match supplied reference");
  }
  preview_wire=rows.front().q+loop.corr;if(closed)preview_wire-=loop.c.damping*loop.filtered;
  return_gate_s=declare_parameter<double>("return_gate_s",-1.);
  if(!std::isfinite(return_gate_s)||(return_gate_s!=-1. &&
     (!closed||shared_clock_enabled||return_gate_s<.5||return_gate_s>=rows.back().t)))
   throw std::runtime_error("Invalid fixed-clock return gate");
  if(return_gate_s>=0.){
   const cart::Q held=reference(return_gate_s);
   if((reference(return_gate_s-.5)-held).norm()>1e-8)
    throw std::runtime_error("Return gate requires a fixed reference before return");
   for(const auto& row:rows)if(row.t>=return_gate_s-.5&&row.t<=return_gate_s&&
      (row.q-held).norm()>1e-8)
    throw std::runtime_error("Return gate window contains changing reference");
  }
  previous_ref4=rows.front().q[3];
  topic="/"+side+"_forward_position_controller/commands";
  // Dry run has NO publisher, including during construction.
  if(execute)pub=create_publisher<std_msgs::msg::Float64MultiArray>(topic,1);
  if(execute&&j4ff_enabled)ff_pub=create_publisher<std_msgs::msg::Float64MultiArray>("/right_j4_start_effort_controller/commands",1);
  auto path=declare_parameter<std::string>("log","/tmp/openarm_cartesian_outer_loop.csv");
  terminal_settle_after_s=declare_parameter<double>("terminal_settle_after_s",-1.);
  terminal_position_tolerance_m=declare_parameter<double>("terminal_position_tolerance_mm",3.)/1000.;
  terminal_orientation_tolerance_rad=declare_parameter<double>("terminal_orientation_tolerance_deg",1.)*M_PI/180.;
  if(!std::isfinite(terminal_settle_after_s)||!std::isfinite(terminal_position_tolerance_m)||!std::isfinite(terminal_orientation_tolerance_rad)
      ||terminal_position_tolerance_m<=0.||terminal_orientation_tolerance_rad<=0.)throw std::runtime_error("Invalid terminal timing binding");
  if(terminal_settle_after_s>=0.){
   if(shared_clock_enabled||terminal_settle_after_s>=rows.back().t)throw std::runtime_error("Terminal settle requires a finite outbound reference");
   const auto held=reference(terminal_settle_after_s);
   for(const auto& row:rows)if(row.t>=terminal_settle_after_s&&(row.q-held).norm()>1e-8)
    throw std::runtime_error("Terminal hold contains changing nominal reference");
  }
  completion_path=path+".completion.json";
  failure_path=path+".failure.json";
  if(std::ifstream(path).good()){throw std::runtime_error("Log exists; choose a new path");}
  log.open(path);if(!log)throw std::runtime_error("Cannot create log");log.precision(17);
  log<<"elapsed_s,wall_ns,state_stamp_ns,mode,px_ref,py_ref,pz_ref,px_actual,py_actual,pz_actual,ex,ey,ez,orientation_rad,saturated";
  for(auto group:{"q_ref","q_cmd","q_actual","dq_actual","correction","dq_filtered","damping","q_published"})for(int i=1;i<=7;++i)log<<','<<group<<i;
  log<<",j4_start_ff_nm,nominal_dq4,j4_ff_active,j4_hold_correction_rad,j4_hold_active,j4_hold_limited,j4_withdraw_active,j4_withdraw_duration_s,reference_time_s,trajectory_rate,requested_trajectory_rate,increment_lag_impact_mm,clock_phase,shared_clock_enabled,rotation_error_x_rad,rotation_error_y_rad,rotation_error_z_rad,task_space\n";
  feedback_group=create_callback_group(rclcpp::CallbackGroupType::MutuallyExclusive);
  rclcpp::SubscriptionOptions ingress_options;ingress_options.callback_group=feedback_group;
  sub=create_subscription<sensor_msgs::msg::JointState>("/joint_states",rclcpp::SensorDataQoS().keep_last(1),[this](sensor_msgs::msg::JointState::SharedPtr msg){
   std::lock_guard<std::mutex> lock(ingress_mutex);
   ++ingress.rejected;
   cart::Q nq,nd;for(int j=0;j<7;++j){auto it=std::find(msg->name.begin(),msg->name.end(),model->names[j]);if(it==msg->name.end())return;auto i=std::distance(msg->name.begin(),it);if(size_t(i)>=msg->position.size()||size_t(i)>=msg->velocity.size())return;nq[j]=msg->position[i];nd[j]=msg->velocity[i];}
   if(!nq.allFinite()||!nd.allFinite()){return;}
   ingress.q=nq;ingress.dq=nd;ingress.stamp=rclcpp::Time(msg->header.stamp).nanoseconds();ingress.state_time=Clock::now();ingress.received=true;++ingress.accepted;--ingress.rejected;
  },ingress_options);
  guard_sub=create_subscription<std_msgs::msg::Float64MultiArray>("/"+side+"_cartesian_passive_guard",1,[this](std_msgs::msg::Float64MultiArray::SharedPtr msg){
   std::lock_guard<std::mutex> lock(ingress_mutex);
   if(msg->data.size()!=9){ingress.guard_ok=false;return;}
   const double host=std::chrono::duration<double>(Clock::now().time_since_epoch()).count();
   ingress.guard_ok=msg->data[0]==1. && host-msg->data[1]>=0 && host-msg->data[1]<.06;
   for(int i=0;i<7;++i)ingress.wire[i]=msg->data[i+2];
   ingress.guard_time=Clock::now();
  },ingress_options);
  timer=create_wall_timer(std::chrono::milliseconds(20),[this](){try{tick();}catch(const std::exception& e){begin_stop(e.what());}});
  RCLCPP_INFO(get_logger(),"mode=%s execute=%d limiter=%s gravity=%s (unchanged), topic=%s",mode.c_str(),execute,limiter.c_str(),gravity.c_str(),topic.c_str());
 }
 int64_t stamp=0;
 cart::Q reference(double t)const{
  auto it=std::upper_bound(rows.begin(),rows.end(),t,[](double x,const Row& r){return x<r.t;});
  if(it==rows.end())return rows.back().q;
  if(it==rows.begin())return rows.front().q;
  auto a=it-1;return a->q+(it->q-a->q)*((t-a->t)/(it->t-a->t));
 }
 void tick(){
  auto now=Clock::now();
  {std::lock_guard<std::mutex> lock(ingress_mutex);
   if(ingress.received){q=ingress.q;dq=ingress.dq;stamp=ingress.stamp;last_state=ingress.state_time;received=true;}
   if(ingress.guard_time!=Clock::time_point{}){guard_ok=ingress.guard_ok;guard_received=ingress.guard_time;wire_ref=ingress.wire;}}
  struct TickTiming { Clock::time_point began;double& destination;~TickTiming(){destination=std::chrono::duration<double>(Clock::now()-began).count();} } timing{now,previous_tick_runtime_s};
  if(stop_signal&&!stopping)begin_stop("Operator stop signal");
  if(stopping){publish_ff(0.);if(!j4ff_enabled||std::chrono::duration<double>(now-stop_started).count()>=.2){timer->cancel();rclcpp::shutdown();}return;}
  if(!received){if(std::chrono::duration<double>(now-waiting).count()>5)throw std::runtime_error("No complete joint feedback");return;}

  if(!actual_base_xyz_floor_m.empty()){
   const Eigen::Vector3d xyz=model->fk(q).block<3,1>(0,3);
   for(int axis=0;axis<3;++axis){
    const double floor=actual_base_xyz_floor_m[axis];
    if(!std::isfinite(xyz[axis])||xyz[axis]<floor)
     throw std::runtime_error(std::string("Feedback FK base ")+"XYZ"[axis]+" "+std::to_string(xyz[axis])+" m violates floor "+std::to_string(floor)+" m");
   }
  }
  if(!actual_base_z_floor_m.empty()){
   const double actual_z=model->fk(q)(2,3);
   const double floor=actual_base_z_floor_m.front();
   if(!std::isfinite(actual_z)||actual_z<floor)
    throw std::runtime_error("Feedback FK base Z "+std::to_string(actual_z)+" m violates floor "+std::to_string(floor)+" m");
  }
  if(execute&&j4ff_enabled&&(count_publishers("/right_j4_start_effort_controller/commands")!=1||count_subscribers("/right_j4_start_effort_controller/commands")<1))throw std::runtime_error("J4 effort controller unavailable or competing publisher");
  if(execute&&count_publishers(topic)!=1)throw std::runtime_error("Competing position publisher");
  if(execute&&(!guard_ok||std::chrono::duration<double>(now-guard_received).count()>.06)){
   // Allow DDS discovery before the first command. Once started, keep the
   // existing immediate stop on loss of the independent monitor.
   if(!started&&guard_received==Clock::time_point{}&&now-waiting<std::chrono::seconds(5))return;
   throw std::runtime_error("Existing passive CAN monitor unavailable/faulted/stale");
  }
  if(!started){
   if(execute)for(int i=0;i<7;++i){if(!std::isfinite(expected_actual[i])||!std::isfinite(expected_reference[i])||std::abs(q[i]-expected_actual[i])>=.003||cart::position_code(wire_ref[i])!=cart::position_code(expected_reference[i])||cart::position_code(rows.front().q[i]+loop.corr[i]+(j4hold_enabled&&i==3?j4hold->correction:0.)-(closed?loop.c.damping*loop.filtered[i]:0.))!=cart::position_code(expected_reference[i]))throw std::runtime_error("Initial actual/retained reference does not match reviewed plan");}
   start=last_tick=now;started=true;
  }double t=std::chrono::duration<double>(now-start).count();double dt=t==0?.02:std::chrono::duration<double>(now-last_tick).count();last_tick=now;
  if((shared_clock_enabled?shared_clock.tau:t)>rows.back().t+extra_hold){
   if(terminal_settle_after_s>=0.){begin_stop("Terminal hold did not settle within reference window");return;}
   if(!ended){log.flush();RCLCPP_INFO(get_logger(),"Finite run complete; last command retained by controller.");ended=true;}begin_stop("");return;}
  if(shared_clock_enabled&&t>0.)shared_clock.advance(q,execute?wire_ref:preview_wire,model->jac(q),dt,rows.back().t+extra_hold+.1);
  const double reference_time=shared_clock_enabled?shared_clock.tau:t;
  if(return_gate_s>=0.&&!return_gate_passed&&t>=return_gate_s-.55){
   const auto actual=model->fk(q);
   const auto goal=model->fk(reference(return_gate_s));
   if(cart::rotation_error(goal.block<3,3>(0,0),actual.block<3,3>(0,0)).norm()<=.05235987755982989){
    if(return_orientation_ok_since<0.)return_orientation_ok_since=t;
   }else return_orientation_ok_since=-1.;
   return_hold_window.push_back({t,actual.block<3,1>(0,3)});
   while(!return_hold_window.empty()&&return_hold_window.front().t<t-.5)
    return_hold_window.pop_front();
   if(t>=return_gate_s){
    // Evaluate every recorded sample in the fixed hold against the endpoint.
    bool ready=t-return_hold_window.front().t>=.47;
    for(const auto& sample:return_hold_window){
     ready=ready&&(sample.actual-goal.block<3,1>(0,3)).norm()<=.002
                &&(sample.actual-actual.block<3,1>(0,3)).norm()<=.0005;
    }
    ready=ready&&return_orientation_ok_since>=0.&&t-return_orientation_ok_since>=.47;
    if(!ready)throw std::runtime_error("Forward hold did not settle; return not started");
    return_gate_passed=true;
    RCLCPP_INFO(get_logger(),"Forward hold gate passed");
   }
  }
  cart::Q ref=shared_clock_enabled?shared_clock.sample(reference_time):reference(t);
  bool integrate=true;
  for(size_t i=0;i<freeze_correction_windows.size();i+=2)
   if(reference_time>=freeze_correction_windows[i]&&reference_time<freeze_correction_windows[i+1])integrate=false;
  auto r=loop.step(*model,ref,q,dq,dt,closed,!(seed_first_command&&t==0.),integrate);
  j4withdraw_applied=false;
  if(j4hold_enabled){
   bool hold=false;for(size_t i=0;i<j4hold_windows.size();i+=2)hold=hold||(t>=j4hold_windows[i]&&t<j4hold_windows[i+1]);
   if(j4withdraw_enabled){
    bool movement=false;
    for(size_t i=j4initial_withdraw_start>=0?0:2;i<j4hold_windows.size();i+=2){
     const double begin=i==0?j4initial_withdraw_start:j4hold_windows[i-1],end=j4hold_windows[i];
     if(t>=begin&&t<end){
      movement=true;
      if(last_withdraw_interval!=int(i)){
       j4withdraw->begin(begin,j4hold->correction,reference(end)[3]-reference(begin)[3]);last_withdraw_interval=int(i);
      }
      if(j4withdraw->active){j4hold->correction=j4withdraw->value(t);j4withdraw_applied=true;}
     }
    }
    if(!movement)j4withdraw->cancel(); // retain current correction; never zero on a stage switch
   }
   const double lever=model->jac(q).col(3).norm();
   r.cmd[3]=j4hold->step(ref[3],q[3],lever,dt,hold,model->low[3],model->high[3]);
   r.corr[3]=j4hold->correction;r.saturated=r.saturated||j4hold->limited;
  }
  if(std::chrono::duration<double>(Clock::now()-last_state).count()>.1)throw std::runtime_error("Feedback older than 100ms");
  cart::Q published;for(int i=0;i<7;++i)published[i]=cart::stable_position(r.cmd[i]);
  preview_wire=published;
  // Existing experiment reference-error and instantaneous-speed gates retained.
  if(execute&&((r.cmd-q).cwiseAbs().maxCoeff()>.08||dq.cwiseAbs().maxCoeff()>.35))throw std::runtime_error("Existing reference-error/speed gate");
  double nominal_dq4=t==0?0.:(ref[3]-previous_ref4)/dt;previous_ref4=ref[3];
  double extra_ff=j4ff.step(nominal_dq4,r.cmd[3]-q[3],r.filtered[3],dt,j4ff_enabled);
  log<<t<<','<<std::chrono::system_clock::now().time_since_epoch().count()<<','<<stamp<<','<<(closed?"closed":"open");for(auto v:{r.target,r.actual,r.error})for(int i=0;i<3;++i)log<<','<<v[i];log<<','<<r.orientation<<','<<r.saturated;
  for(auto v:{ref,r.cmd,q,dq,r.corr,r.filtered,r.damping,published})for(int i=0;i<7;++i)log<<','<<v[i];
  log<<','<<extra_ff<<','<<nominal_dq4<<','<<j4ff.active<<','<<(j4hold_enabled?j4hold->correction:0.)<<','<<(j4hold_enabled&&j4hold->active)<<','<<(j4hold_enabled&&j4hold->limited)<<','<<j4withdraw_applied<<','<<(j4withdraw_enabled?j4withdraw->duration:0.)<<','<<reference_time<<','<<(shared_clock_enabled?shared_clock.rate:1.)<<','<<(shared_clock_enabled?shared_clock.requested:1.)<<','<<(shared_clock_enabled?shared_clock.impact:0.)<<','<<(shared_clock_enabled?shared_clock.phase:-1)<<','<<shared_clock_enabled;
  for(int i=0;i<3;++i)log<<','<<r.rotation_error_base[i];
  log<<','<<(loop.c.pose6d?"pose6d":"xyz")<<'\n';
  if(execute){std_msgs::msg::Float64MultiArray m;m.data.assign(published.data(),published.data()+7);pub->publish(m);publish_ff(extra_ff);}
  if(terminal_settle_after_s>=0.&&reference_time>=terminal_settle_after_s){
   const auto final_pose=model->fk(rows.back().q);const auto actual=model->fk(q);
   const double position_error=(actual.block<3,1>(0,3)-final_pose.block<3,1>(0,3)).norm();
   const double angle=cart::rotation_error(final_pose.block<3,3>(0,0),actual.block<3,3>(0,0)).norm();
   const bool within=position_error<=terminal_position_tolerance_m&&angle<=terminal_orientation_tolerance_rad
      &&dq.cwiseAbs().maxCoeff()<=.12;
   terminal_samples.push_back({t,actual.block<3,1>(0,3),within});
   while(!terminal_samples.empty()&&terminal_samples.front().t<t-.5)terminal_samples.pop_front();
   bool settled=t-terminal_samples.front().t>=.47;
   for(const auto& sample:terminal_samples)settled=settled&&sample.within&&(sample.actual-actual.block<3,1>(0,3)).norm()<=.0005;
   if(settled){
    log.flush();std::ofstream completion(completion_path);
    completion.precision(17);completion<<"{\"settled\":true,\"elapsed_s\":"<<t
      <<",\"motion_end_s\":"<<terminal_settle_after_s<<",\"position_error_m\":"<<position_error
      <<",\"orientation_error_rad\":"<<angle<<",\"stable_window_s\":"<<t-terminal_samples.front().t<<"}";
    completion.close();begin_stop("");
   }
  }
 }
};
int main(int argc,char**argv){rclcpp::init(argc,argv,rclcpp::InitOptions(),rclcpp::SignalHandlerOptions::None);std::signal(SIGINT,request_signal_stop);std::signal(SIGTERM,request_signal_stop);bool failed=false;try{auto node=std::make_shared<Node>();rclcpp::executors::MultiThreadedExecutor executor(rclcpp::ExecutorOptions(),2);executor.add_node(node);executor.spin();failed=node->failed;}catch(const std::exception&e){fprintf(stderr,"%s\n",e.what());rclcpp::shutdown();return 1;}if(rclcpp::ok())rclcpp::shutdown();return failed?1:0;}
