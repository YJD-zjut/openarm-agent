// Trajectory tracking: feedforward + PD (+ optional Cartesian correction).
// CSV: time_s,q1..q7,dq1..dq7,tau_g1..tau_g7 (dq/tau optional).
#include "gravity_model_final.hpp"
#include <openarm/can/socket/openarm.hpp>
#include <openarm/damiao_motor/dm_motor_constants.hpp>
#include <sys/file.h>
#include <fcntl.h>
#include <unistd.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using namespace openarm::damiao_motor;
using namespace std::chrono_literals;
using Vec7 = std::array<double, 7>;
using openarm::can::socket::OpenArm;
using openarm_gravity_final::GravityWithPayload;

namespace {
constexpr double PI = 3.14159265358979323846;
constexpr double DT = 0.02;
constexpr Vec7 HOME{{0., 0., 0., PI / 2., 0., 0., 0.}};
constexpr Vec7 LOWER{{-1.396263, -0.17453267320510335, -1.570796, 0.,
                      -1.570796, -0.785398, -1.570796}};
constexpr Vec7 UPPER{{3.490659, 3.3161253267948965, 1.570796, 2.443461,
                      1.570796, 0.785398, 1.570796}};
constexpr Vec7 KP{{70, 70, 70, 60, 10, 10, 10}};
constexpr Vec7 KD{{2.75, 2.5, 2.0, 2.0, 0.7, 0.6, 0.5}};
constexpr double GRIPPER_KP = 10.0;
constexpr double GRIPPER_KD = 0.5;
constexpr std::array<MotorType, 7> MOTOR_TYPES{{MotorType::DM8009, MotorType::DM8009,
    MotorType::DM4340, MotorType::DM4340, MotorType::DM4310, MotorType::DM4310, MotorType::DM4310}};

std::atomic<bool> interrupted{false};
void on_signal(int) { interrupted = true; }

struct Row { double t; Vec7 q; Vec7 dq; Vec7 tau; bool has_dq; bool has_tau; };

struct Args {
  std::string can = "can0";
  std::string urdf = "src/openarm_description/assets/robot/openarm_v1.0/urdf/example/v1.urdf";
  std::string payload = "experiments/openarm_right_payload_final.csv";
  std::string csv;
  std::string log = "/tmp/traj_track_log.csv";
  std::string summary = "/tmp/traj_track_summary.csv";
  double speed = 1.0;
  double cart_gain = 0.0;
  double max_cart_corr = 0.02;
  bool gen = false;
  double duration = 20.0;
  double amp = 0.10;
  double freq_scale = 1.0;   // multiplies all joint frequencies
  bool execute = false;
};

void require(bool ok, const std::string& m) { if (!ok) throw std::runtime_error(m); }
double parse_number(const std::string& s) {
  std::size_t p = 0; const double x = std::stod(s, &p);
  require(p == s.size() && std::isfinite(x), "Bad number: " + s); return x;
}
std::vector<std::string> split_csv(const std::string& line) {
  std::vector<std::string> out; std::string c; std::stringstream ss(line);
  while (std::getline(ss, c, ',')) out.push_back(c);
  return out;
}

Args parse_args(int argc, char** argv) {
  Args a;
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    auto next = [&]() { require(i + 1 < argc, "Missing value for " + arg); return std::string(argv[++i]); };
    if (arg == "--can") a.can = next();
    else if (arg == "--urdf") a.urdf = next();
    else if (arg == "--payload") a.payload = next();
    else if (arg == "--csv") a.csv = next();
    else if (arg == "--log") a.log = next();
    else if (arg == "--summary") a.summary = next();
    else if (arg == "--speed") a.speed = parse_number(next());
    else if (arg == "--cart-gain") a.cart_gain = parse_number(next());
    else if (arg == "--max-cart-corr") a.max_cart_corr = parse_number(next());
    else if (arg == "--gen") a.gen = true;
    else if (arg == "--duration") a.duration = parse_number(next());
    else if (arg == "--amp") a.amp = parse_number(next());
    else if (arg == "--freq-scale") a.freq_scale = parse_number(next());
    else if (arg == "--execute") a.execute = true;
    else if (arg == "--help" || arg == "-h") {
      std::cout << "openarm_traj_track_final --csv FILE [--speed 1.0] [--cart-gain 0]\n";
      std::exit(0);
    } else throw std::runtime_error("Unknown argument: " + arg);
  }
  require(a.can == "can0", "Restricted to can0");
  require(a.gen || !a.csv.empty(), "--csv or --gen is required");
  require(a.duration >= 3.0 && a.duration <= 120.0, "--duration must be within 3..120");
  require(a.amp > 0.01 && a.amp <= 0.25, "--amp must be within 0.01..0.25");
  require(a.freq_scale > 0.1 && a.freq_scale <= 8.0, "--freq-scale must be within 0.1..8.0");
  require(a.speed >= 1.0 && a.speed <= 10.0, "--speed must be within 1..10");
  require(a.execute, "Hardware motion requires --execute");
  return a;
}

std::vector<Row> load_csv(const std::string& path) {
  std::ifstream in(path);
  require(bool(in), "Cannot open " + path);
  std::string line;
  require(bool(std::getline(in, line)), "Empty CSV");
  if (!line.empty() && line.back() == '\r') line.pop_back();
  auto head = split_csv(line);
  int c_t = -1, c_q = -1, c_dq = -1, c_tau = -1;
  for (std::size_t i = 0; i < head.size(); ++i) {
    if (head[i] == "time_s" || head[i] == "t") c_t = static_cast<int>(i);
    else if (head[i] == "q1" || head[i] == "cmd1") c_q = static_cast<int>(i);
    else if (head[i] == "dq1") c_dq = static_cast<int>(i);
    else if (head[i] == "tau_g1") c_tau = static_cast<int>(i);
  }
  require(c_t >= 0 && c_q >= 0, "CSV needs a time column and q1..q7 (or cmd1..cmd7)");
  std::vector<Row> rows;
  while (std::getline(in, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line.empty()) continue;
    auto f = split_csv(line);
    Row r{};
    r.t = parse_number(f[c_t]);
    for (int j = 0; j < 7; ++j) r.q[j] = parse_number(f[c_q + j]);
    r.has_dq = c_dq >= 0;
    r.has_tau = c_tau >= 0;
    if (r.has_dq) for (int j = 0; j < 7; ++j) r.dq[j] = parse_number(f[c_dq + j]);
    if (r.has_tau) for (int j = 0; j < 7; ++j) r.tau[j] = parse_number(f[c_tau + j]);
    rows.push_back(r);
  }
  require(rows.size() >= 3, "CSV too short");
  if (!rows.front().has_dq) {
    for (std::size_t k = 0; k < rows.size(); ++k) {
      const std::size_t a = (k == 0) ? 0 : k - 1;
      const std::size_t b = (k + 1 < rows.size()) ? k + 1 : k;
      const double dt = std::max(1e-6, rows[b].t - rows[a].t);
      for (int j = 0; j < 7; ++j) rows[k].dq[j] = (rows[b].q[j] - rows[a].q[j]) / dt;
    }
  }
  return rows;
}

int acquire_can_lock() {
  const int fd = ::open("/tmp/openarm_v6_can0_single_owner_final.lock", O_CREAT | O_RDWR, 0666);
  require(fd >= 0, "Cannot open CAN lock");
  if (::flock(fd, LOCK_EX | LOCK_NB) != 0) { ::close(fd); throw std::runtime_error("Another CAN owner is active"); }
  return fd;
}
void refresh_state(OpenArm& arm) {
  for (int a = 0; a < 20; ++a) {
    std::array<std::uint64_t, 7> before{};
    for (int j = 0; j < 7; ++j) before[j] = arm.get_arm().get_link_stats(j).responses;
    arm.refresh_all(); arm.recv_all(10000); std::this_thread::sleep_for(5ms);
    bool ok = true;
    for (int j = 0; j < 7; ++j)
      if (arm.get_arm().get_link_stats(j).responses <= before[j]) { ok = false; break; }
    if (ok) break;
  }
  require(arm.is_bus_healthy(), "CAN bus not healthy");
}
void read_state(OpenArm& arm, Vec7& q, Vec7& dq) {
  const auto m = arm.get_arm().get_motors();
  require(m.size() == 7, "Expected seven motors");
  for (int j = 0; j < 7; ++j) {
    q[j] = m[j].get_position(); dq[j] = m[j].get_velocity();
    require(std::isfinite(q[j]) && std::isfinite(dq[j]), "Non-finite J" + std::to_string(j + 1));
    require(!m[j].has_error(), "Motor error J" + std::to_string(j + 1));
  }
}
void send_step(OpenArm& arm, const Vec7& q_des, const Vec7& dq_des, const Vec7& tau, double grip) {
  std::vector<MITParam> c; c.reserve(7);
  for (int j = 0; j < 7; ++j) c.push_back({KP[j], KD[j], q_des[j], dq_des[j], tau[j]});
  arm.get_gripper().set_position_mit(grip, GRIPPER_KP, GRIPPER_KD);
  arm.get_arm().mit_control_all(c);
  arm.recv_all(5000);
  require(arm.is_bus_healthy(), "CAN bus unhealthy");
  const auto m = arm.get_arm().get_motors();
  for (int j = 0; j < 7; ++j)
    require(m[j].is_enabled() && !m[j].has_error(), "Motor fault J" + std::to_string(j + 1));
}
double s5(double u) { u = std::clamp(u, 0.0, 1.0); return u * u * u * (10.0 + u * (-15.0 + 6.0 * u)); }
using P3 = std::array<double, 3>;
P3 fk(GravityWithPayload& m, const Vec7& q) { return m.hand_tcp_training_axes_position(q); }

std::array<std::array<double, 7>, 3> jacobian(GravityWithPayload& m, const Vec7& q) {
  constexpr double eps = 1e-4;
  const auto p0 = fk(m, q);
  std::array<std::array<double, 7>, 3> J{};
  for (int j = 0; j < 7; ++j) {
    Vec7 qq = q; qq[j] += eps;
    const auto p = fk(m, qq);
    for (int r = 0; r < 3; ++r) J[r][j] = (p[r] - p0[r]) / eps;
  }
  return J;
}
Vec7 dls_step(const std::array<std::array<double, 7>, 3>& J, const P3& e, double lambda = 0.02) {
  double A[3][3];
  for (int r = 0; r < 3; ++r)
    for (int c = 0; c < 3; ++c) {
      double s = 0.0;
      for (int k = 0; k < 7; ++k) s += J[r][k] * J[c][k];
      A[r][c] = s + (r == c ? lambda * lambda : 0.0);
    }
  double b[3] = {e[0], e[1], e[2]};
  for (int i = 0; i < 3; ++i) {
    int piv = i;
    for (int r = i + 1; r < 3; ++r) if (std::abs(A[r][i]) > std::abs(A[piv][i])) piv = r;
    if (std::abs(A[piv][i]) < 1e-12) return Vec7{};
    if (piv != i) { for (int c = 0; c < 3; ++c) std::swap(A[i][c], A[piv][c]); std::swap(b[i], b[piv]); }
    for (int r = i + 1; r < 3; ++r) {
      const double f = A[r][i] / A[i][i];
      for (int c = i; c < 3; ++c) A[r][c] -= f * A[i][c];
      b[r] -= f * b[i];
    }
  }
  double y[3];
  for (int i = 2; i >= 0; --i) {
    double s = b[i];
    for (int c = i + 1; c < 3; ++c) s -= A[i][c] * y[c];
    y[i] = s / A[i][i];
  }
  Vec7 dq{};
  for (int j = 0; j < 7; ++j) dq[j] = J[0][j] * y[0] + J[1][j] * y[1] + J[2][j] * y[2];
  return dq;
}
}  // namespace

int main(int argc, char** argv) {
  int lock_fd = -1;
  std::unique_ptr<OpenArm> arm;
  std::unique_ptr<GravityWithPayload> model;
  bool enabled = false;
  double grip_hold = 0.0;
  try {
    std::signal(SIGINT, on_signal);
    std::signal(SIGTERM, on_signal);
    const Args args = parse_args(argc, argv);
    std::vector<Row> rows;
    if (args.gen) {
      const double f[7] = {0.040, 0.055, 0.070, 0.030, 0.085, 0.100, 0.065};
      const double ph[7] = {0.0, 1.1, 2.3, 0.7, 3.1, 1.9, 4.2};
      const double a[7] = {1.00, 0.80, 0.60, 0.50, 0.50, 0.45, 0.55};
      const int n = static_cast<int>(args.duration / DT);
      for (int k = 0; k <= n; ++k) {
        const double tt = k * DT;
        Row r{};
        r.t = tt;
        r.has_dq = true;
        r.has_tau = false;
        for (int j = 0; j < 7; ++j) {
          const double w = 2.0 * PI * f[j] * args.freq_scale;
          r.q[j] = HOME[j] + args.amp * a[j] * std::sin(w * tt + ph[j]);
          r.dq[j] = args.amp * a[j] * w * std::cos(w * tt + ph[j]);
        }
        rows.push_back(r);
      }
      std::cout << "GEN complex trajectory: duration=" << args.duration
                << " s amp=" << args.amp << " rad freq_scale=" << args.freq_scale << "\n";
    } else {
      rows = load_csv(args.csv);
    }
    std::cout << std::fixed << std::setprecision(3) << "CSV rows=" << rows.size()
              << " duration=" << rows.back().t << " s, dq "
              << (rows.front().has_dq ? "from CSV" : "derived") << ", tau_g "
              << (rows.front().has_tau ? "from CSV" : "from model") << '\n';

    model = std::make_unique<GravityWithPayload>(args.urdf, args.payload);
    lock_fd = acquire_can_lock();
    arm = std::make_unique<OpenArm>(args.can, true);
    arm->init_arm_motors(std::vector<MotorType>(MOTOR_TYPES.begin(), MOTOR_TYPES.end()),
                         {1, 2, 3, 4, 5, 6, 7}, {0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17});
    arm->init_gripper_motor(MotorType::DM4310, 0x08, 0x18);
    arm->set_callback_mode_all(CallbackMode::STATE);
    for (int i = 0; i < 4; ++i) refresh_state(*arm);

    Vec7 q{}, dq{};
    read_state(*arm, q, dq);
    std::cout << "Clear the workspace, E-stop ready. Press Enter to enable.\n" << std::flush;
    std::string line;
    if (!std::getline(std::cin, line)) throw std::runtime_error("Cancelled");
    if (interrupted) throw std::runtime_error("Interrupt before enable");

    const auto gm = arm->get_gripper().get_motors();
    require(gm.size() == 1, "Gripper missing");
    grip_hold = gm[0].get_position();
    arm->set_callback_mode_all(CallbackMode::IGNORE);
    arm->get_arm().enable_all();
    arm->get_gripper().enable_all();
    enabled = true;
    arm->recv_all(2000);
    arm->set_callback_mode_all(CallbackMode::STATE);
    for (int i = 0; i < 5; ++i) refresh_state(*arm);

    read_state(*arm, q, dq);
    {
      const Vec7 q0 = rows.front().q;
      double d = 0.0;
      for (int j = 0; j < 7; ++j) d = std::max(d, std::abs(q0[j] - q[j]));
      if (d > 0.005) {
        const double T = std::max(2.0, 1.875 * d / 0.30);
        const int n = static_cast<int>(std::ceil(T / DT));
        std::cout << "RAMP to CSV start: max_delta=" << d << " rad over " << T << " s\n" << std::flush;
        auto nx = std::chrono::steady_clock::now();
        const Vec7 q_start = q;
        for (int k = 0; k <= n; ++k) {
          if (interrupted) throw std::runtime_error("Interrupted");
          const double u = s5(static_cast<double>(k) / n);
          Vec7 c{};
          for (int j = 0; j < 7; ++j) c[j] = q_start[j] + u * (q0[j] - q_start[j]);
          nx += std::chrono::milliseconds(20);
          send_step(*arm, c, Vec7{}, model->evaluate(c).all, grip_hold);
          std::this_thread::sleep_until(nx);
        }
      }
    }

    std::ofstream log(args.log), sum(args.summary);
    require(bool(log) && bool(sum), "Cannot open outputs");
    log << "t,q1,q2,q3,q4,q5,q6,q7,qr1,qr2,qr3,qr4,qr5,qr6,qr7,"
           "rx,ry,rz,tx,ty,tz,joint_err_max,cart_x,cart_y,cart_z,cart_err_mm\n";

    double max_joint = 0.0, sum_joint2 = 0.0, max_cart = 0.0, sum_cart2 = 0.0;
    std::size_t samples = 0;
    auto next = std::chrono::steady_clock::now();
    const double scale = args.speed;

    for (std::size_t k = 0; k < rows.size(); ++k) {
      if (interrupted) throw std::runtime_error("Interrupted during tracking");
      const Row& r = rows[k];
      read_state(*arm, q, dq);
      const P3 pr = fk(*model, r.q);
      const P3 pm = fk(*model, q);
      Vec7 cmd = r.q;
      if (args.cart_gain > 0.0) {
        const P3 e{{pr[0] - pm[0], pr[1] - pm[1], pr[2] - pm[2]}};
        const auto J = jacobian(*model, r.q);
        const Vec7 dc = dls_step(J, e, 0.02);
        for (int j = 0; j < 7; ++j)
          cmd[j] = std::clamp(cmd[j] + std::clamp(args.cart_gain * dc[j], -args.max_cart_corr,
                                                  args.max_cart_corr),
                              LOWER[j] + 0.02, UPPER[j] - 0.02);
      }
      const Vec7 tau = r.has_tau ? r.tau : model->evaluate(cmd).all;
      next += std::chrono::milliseconds(static_cast<int>(std::lround(DT * 1000 * scale)));
      send_step(*arm, cmd, r.dq, tau, grip_hold);
      read_state(*arm, q, dq);

      double jm = 0.0;
      for (int j = 0; j < 7; ++j) jm = std::max(jm, std::abs(q[j] - r.q[j]));
      const P3 pm2 = fk(*model, q);
      const double cx = (pm2[0] - pr[0]) * 1000.0, cy = (pm2[1] - pr[1]) * 1000.0,
                   cz = (pm2[2] - pr[2]) * 1000.0;
      const double ce = std::sqrt(cx * cx + cy * cy + cz * cz);
      max_joint = std::max(max_joint, jm);
      sum_joint2 += jm * jm;
      max_cart = std::max(max_cart, ce);
      sum_cart2 += ce * ce;
      ++samples;

      log << (r.t * scale) << std::fixed << std::setprecision(6);
      for (double v : q) log << ',' << v;
      for (double v : r.q) log << ',' << v;
      log << ',' << pr[0] << ',' << pr[1] << ',' << pr[2] << ',' << pm2[0] << ',' << pm2[1]
          << ',' << pm2[2] << ',' << jm << ',' << cx << ',' << cy << ',' << cz << ',' << ce << '\n';
      if (k % 50 == 0)
        std::cout << std::fixed << std::setprecision(3) << "t=" << (r.t * scale)
                  << " joint_max=" << jm << " rad  cart=" << ce << "mm\n" << std::flush;
      std::this_thread::sleep_until(next);
    }

    const double rms_joint = std::sqrt(sum_joint2 / std::max<std::size_t>(1, samples));
    const double rms_cart = std::sqrt(sum_cart2 / std::max<std::size_t>(1, samples));
    std::cout << std::fixed << std::setprecision(4)
              << "\n====== TRACKING SUMMARY ======\n"
              << "samples=" << samples << "  speed_scale=" << args.speed
              << "  cart_gain=" << args.cart_gain << '\n'
              << "joint: max=" << max_joint << " rad (" << (max_joint * 180 / PI) << " deg)"
              << "  rms=" << rms_joint << " rad\n"
              << "cart : max=" << max_cart << " mm  rms=" << rms_cart << " mm\n"
              << "log=" << args.log << '\n' << std::flush;
    sum << "samples,speed_scale,cart_gain,joint_max_rad,joint_rms_rad,cart_max_mm,cart_rms_mm\n"
        << samples << ',' << args.speed << ',' << args.cart_gain << ',' << max_joint << ','
        << rms_joint << ',' << max_cart << ',' << rms_cart << '\n';
    sum.flush();

    std::cout << "HOLD_ACTIVE: support the arm, then press Enter to disable.\n" << std::flush;
    std::getline(std::cin, line);
    arm->get_arm().disable_all();
    arm->get_gripper().disable_all();
    enabled = false;
    if (lock_fd >= 0) ::close(lock_fd);
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "TRACK ERROR: " << e.what() << '\n';
    if (enabled && arm) {
      std::cerr << "SUPERVISED HOLD: support the arm, press Enter to disable.\n";
      std::string line;
      try { std::getline(std::cin, line); } catch (...) {}
      try { arm->get_arm().disable_all(); arm->get_gripper().disable_all(); } catch (...) {}
    }
    if (lock_fd >= 0) ::close(lock_fd);
    return 1;
  }
}
