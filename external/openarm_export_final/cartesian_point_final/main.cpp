// Continuous Cartesian waypoint test from HOME: +50 mm in X, then +50 mm in Y,
// then +50 mm in Z. The end effector is NOT returned to HOME between legs.
// --mode closed : IK feedforward + bounded integral correction (recommended)
// --mode open   : IK feedforward only, no task feedback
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

struct Args {
  std::string can = "can0";
  std::string urdf = "src/openarm_description/assets/robot/openarm_v1.0/urdf/example/v1.urdf";
  std::string payload = "experiments/openarm_right_payload_final.csv";
  std::string log = "/tmp/xyz_waypoints_log.csv";
  std::string mode = "closed";
  double step_mm = 50.0;
  double ramp_s = 2.5;
  double leg_s = 5.0;
  double corr_rate = 0.0004;
  double max_corr = 0.08;
  double deadband_mm = 1.0;
  double damp = 0.06;        // velocity feedback on the command, seconds
  bool execute = false;
};

void require(bool ok, const std::string& m) { if (!ok) throw std::runtime_error(m); }
double parse_number(const std::string& s) {
  std::size_t p = 0; const double x = std::stod(s, &p);
  require(p == s.size() && std::isfinite(x), "Bad number: " + s); return x;
}

Args parse_args(int argc, char** argv) {
  Args a;
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    auto next = [&]() { require(i + 1 < argc, "Missing value for " + arg); return std::string(argv[++i]); };
    if (arg == "--can") a.can = next();
    else if (arg == "--urdf") a.urdf = next();
    else if (arg == "--payload") a.payload = next();
    else if (arg == "--mode") a.mode = next();
    else if (arg == "--log") a.log = next();
    else if (arg == "--step-mm") a.step_mm = parse_number(next());
    else if (arg == "--ramp") a.ramp_s = parse_number(next());
    else if (arg == "--leg") a.leg_s = parse_number(next());
    else if (arg == "--corr-rate") a.corr_rate = parse_number(next());
    else if (arg == "--max-corr") a.max_corr = parse_number(next());
    else if (arg == "--deadband-mm") a.deadband_mm = parse_number(next());
    else if (arg == "--damp") a.damp = parse_number(next());
    else if (arg == "--execute") a.execute = true;
    else if (arg == "--help" || arg == "-h") {
      std::cout << "openarm_xyz_waypoints_final [--mode open|closed] [--step-mm 50]\n"
                   "  [--ramp 2.5] [--leg 5.0] [--execute]\n";
      std::exit(0);
    } else throw std::runtime_error("Unknown argument: " + arg);
  }
  require(a.can == "can0", "Restricted to can0");
  require(a.mode == "open" || a.mode == "closed", "--mode must be open or closed");
  require(a.ramp_s > 0.2 && a.ramp_s < a.leg_s, "--ramp must be positive and < --leg");
  require(a.damp >= 0.0 && a.damp <= 0.30, "--damp must be within 0..0.30 s");
  require(a.execute, "Hardware motion requires --execute");
  return a;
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

void send_step(OpenArm& arm, const Vec7& cmd, const Vec7& tau, double grip) {
  std::vector<MITParam> c; c.reserve(7);
  for (int j = 0; j < 7; ++j) c.push_back({KP[j], KD[j], cmd[j], 0.0, tau[j]});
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

Vec7 solve_ik(GravityWithPayload& m, const P3& target, Vec7 q) {
  for (int it = 0; it < 400; ++it) {
    const auto p = fk(m, q);
    P3 e{{target[0] - p[0], target[1] - p[1], target[2] - p[2]}};
    if (std::sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2]) < 1e-5) break;
    const auto J = jacobian(m, q);
    const Vec7 dq = dls_step(J, e, 0.05);
    for (int j = 0; j < 7; ++j)
      q[j] = std::clamp(q[j] + std::clamp(dq[j], -0.05, 0.05), LOWER[j] + 0.02, UPPER[j] - 0.02);
  }
  return q;
}

void move_to_home(OpenArm& arm, GravityWithPayload& model, const Vec7& q0, double grip) {
  double d = 0.0;
  for (int j = 0; j < 7; ++j) d = std::max(d, std::abs(HOME[j] - q0[j]));
  if (d < 0.005) return;
  const double T = std::max(2.0, 1.875 * d / 0.30);
  const int n = static_cast<int>(std::ceil(T / DT));
  auto next = std::chrono::steady_clock::now();
  for (int k = 0; k <= n; ++k) {
    if (interrupted) throw std::runtime_error("Interrupted");
    const double u = s5(static_cast<double>(k) / n);
    Vec7 cmd{};
    for (int j = 0; j < 7; ++j) cmd[j] = q0[j] + u * (HOME[j] - q0[j]);
    next += std::chrono::milliseconds(20);
    send_step(arm, cmd, model.evaluate(cmd).all, grip);
    std::this_thread::sleep_until(next);
  }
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

    model = std::make_unique<GravityWithPayload>(args.urdf, args.payload);
    const P3 p_home = fk(*model, HOME);
    const double s = args.step_mm / 1000.0;
    std::vector<std::string> names{{"X+", "Y+", "Z+"}};
    std::vector<P3> targets(3);
    targets[0] = P3{{p_home[0] + s, p_home[1], p_home[2]}};
    targets[1] = P3{{targets[0][0], targets[0][1] + s, targets[0][2]}};
    targets[2] = P3{{targets[1][0], targets[1][1], targets[1][2] + s}};

    std::vector<Vec7> q_ik(3);
    Vec7 seed = HOME;
    for (int i = 0; i < 3; ++i) { q_ik[i] = solve_ik(*model, targets[i], seed); seed = q_ik[i]; }

    std::cout << std::fixed << std::setprecision(5) << "MODE " << args.mode
              << "  step=" << args.step_mm << " mm  ramp=" << args.ramp_s << " s  leg="
              << args.leg_s << " s\n"
              << "TCP_HOME " << p_home[0] << ' ' << p_home[1] << ' ' << p_home[2] << '\n';
    for (int i = 0; i < 3; ++i) {
      const auto p = fk(*model, q_ik[i]);
      std::cout << "LEG " << i + 1 << " (" << names[i] << ") target " << std::setprecision(4)
                << targets[i][0] << ' ' << targets[i][1] << ' ' << targets[i][2]
                << "  ik_residual=" << std::setprecision(3)
                << 1000 * std::sqrt(std::pow(targets[i][0] - p[0], 2) +
                                    std::pow(targets[i][1] - p[1], 2) +
                                    std::pow(targets[i][2] - p[2], 2)) << " mm\n";
      std::cout << std::setprecision(4) << "   q_ik:";
      for (double v : q_ik[i]) std::cout << ' ' << v;
      std::cout << '\n';
    }

    lock_fd = acquire_can_lock();
    arm = std::make_unique<OpenArm>(args.can, true);
    arm->init_arm_motors(std::vector<MotorType>(MOTOR_TYPES.begin(), MOTOR_TYPES.end()),
                         {1, 2, 3, 4, 5, 6, 7}, {0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17});
    arm->init_gripper_motor(MotorType::DM4310, 0x08, 0x18);
    arm->set_callback_mode_all(CallbackMode::STATE);
    for (int i = 0; i < 4; ++i) refresh_state(*arm);

    Vec7 q{}, dq{};
    read_state(*arm, q, dq);
    std::cout << "\nClear the workspace for the full 15 cm path, E-stop ready.\n"
                 "Press Enter to enable.\n" << std::flush;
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
    move_to_home(*arm, *model, q, grip_hold);

    std::ofstream log(args.log);
    require(bool(log), "Cannot open log");
    log << "leg,t,q1,q2,q3,q4,q5,q6,q7,tx,ty,tz,ex_mm,ey_mm,ez_mm,dist_mm\n";

    Vec7 corr{};
    Vec7 dq_f{};          // low-pass filtered measured joint velocity
    Vec7 q_prev = HOME;
    std::vector<P3> measured_errors;
    std::vector<P3> bands;   // per leg: {min, max, mean} of |e| over the last 2 s
    auto next = std::chrono::steady_clock::now();
    double t_global = 0.0;

    for (int leg = 0; leg < 3; ++leg) {
      const P3& target = targets[leg];
      const int n = static_cast<int>(args.leg_s / DT);
      std::vector<double> tail;
      tail.reserve(200);
      std::cout << "\nLEG " << leg + 1 << "/3 (" << names[leg] << ")\n" << std::flush;
      for (int k = 0; k < n; ++k) {
        if (interrupted) throw std::runtime_error("Interrupted");
        read_state(*arm, q, dq);
        const P3 p = fk(*model, q);
        const P3 e{{target[0] - p[0], target[1] - p[1], target[2] - p[2]}};
        const double dist_mm = 1000.0 * std::sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2]);
        const double u = s5(std::min(1.0, (k * DT) / args.ramp_s));
        if (args.mode == "closed" && dist_mm > args.deadband_mm) {
          const auto J = jacobian(*model, q);
          const Vec7 dq_c = dls_step(J, e, 0.02);
          for (int j = 0; j < 7; ++j) {
            corr[j] += std::clamp(dq_c[j], -args.corr_rate, args.corr_rate);
            corr[j] = std::clamp(corr[j], -args.max_corr, args.max_corr);
          }
        }
        Vec7 cmd{};
        for (int j = 0; j < 7; ++j) {
          dq_f[j] = 0.7 * dq_f[j] + 0.3 * dq[j];
          const double ff = q_prev[j] + u * (q_ik[leg][j] - q_prev[j]);
          // Velocity feedback: subtract a term proportional to measured joint velocity.
          // This damps the integral limit cycle (mostly on Y) without lowering kp
          // or slowing the integral down.
          cmd[j] = std::clamp(ff + corr[j] - args.damp * dq_f[j],
                              LOWER[j] + 0.02, UPPER[j] - 0.02);
        }
        next += std::chrono::milliseconds(20);
        send_step(*arm, cmd, model->evaluate(cmd).all, grip_hold);
        read_state(*arm, q, dq);

        const P3 p2 = fk(*model, q);
        const P3 e2{{target[0] - p2[0], target[1] - p2[1], target[2] - p2[2]}};
        const double d2 = 1000.0 * std::sqrt(e2[0] * e2[0] + e2[1] * e2[1] + e2[2] * e2[2]);
        log << (leg + 1) << ',' << (t_global) << std::fixed << std::setprecision(6);
        for (double v : q) log << ',' << v;
        log << ',' << p2[0] << ',' << p2[1] << ',' << p2[2] << ',' << e2[0] * 1000 << ','
            << e2[1] * 1000 << ',' << e2[2] * 1000 << ',' << d2 << '\n';
        if (k % 25 == 0)
          std::cout << std::fixed << std::setprecision(2) << "  t=" << (k * DT) << " dist=" << d2
                    << "mm ex=" << e2[0] * 1000 << " ey=" << e2[1] * 1000
                    << " ez=" << e2[2] * 1000 << '\n' << std::flush;
        if (k >= n - 100) tail.push_back(d2);
        t_global += DT;
        std::this_thread::sleep_until(next);
      }
      const P3 p3 = fk(*model, q);
      measured_errors.push_back(P3{{(target[0] - p3[0]) * 1000.0, (target[1] - p3[1]) * 1000.0,
                                    (target[2] - p3[2]) * 1000.0}});
      {
        double mn = 1e9, mx = -1e9, sum = 0.0;
        for (double v : tail) { mn = std::min(mn, v); mx = std::max(mx, v); sum += v; }
        const double mean = tail.empty() ? 0.0 : sum / tail.size();
        bands.push_back(P3{{mn, mx, mean}});
        std::cout << "  tail 2s band: min=" << std::setprecision(2) << mn << " max=" << mx
                  << " mean=" << mean << " mm\n" << std::flush;
      }
      q_prev = q_ik[leg];
      log.flush();
    }

    std::cout << "\n============ WAYPOINT SUMMARY (" << args.mode << ") ============\n"
              << "leg  axis   target(m)                  ex      ey      ez     |e|    |e|min |e|max |e|mean\n";
    for (int i = 0; i < 3; ++i) {
      const P3& e = measured_errors[i];
      const double n = std::sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2]);
      std::cout << "  " << i + 1 << "   " << names[i] << "   ";
      std::cout << std::fixed << std::setprecision(4) << targets[i][0] << " " << targets[i][1]
                << " " << targets[i][2] << "   ";
      std::cout << std::setprecision(2) << std::setw(7) << e[0] << std::setw(8) << e[1]
                << std::setw(8) << e[2] << std::setw(8) << n;
      if (i < static_cast<int>(bands.size()))
        std::cout << std::setw(9) << bands[i][0] << std::setw(8) << bands[i][1]
                  << std::setw(9) << bands[i][2];
      std::cout << "  mm\n";
    }
    std::cout << "final damp term (rad):";
    for (int j = 0; j < 7; ++j) std::cout << ' ' << std::setprecision(4) << (-args.damp * dq_f[j]);
    std::cout << "\nintegral corr (rad):";
    for (int j = 0; j < 7; ++j) std::cout << ' ' << std::setprecision(4) << corr[j];
    std::cout << "\nlog=" << args.log << '\n' << std::flush;

    std::cout << "HOLD_ACTIVE: support the arm, then press Enter to disable.\n" << std::flush;
    std::getline(std::cin, line);
    arm->get_arm().disable_all();
    arm->get_gripper().disable_all();
    enabled = false;
    if (lock_fd >= 0) ::close(lock_fd);
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "XYZ ERROR: " << e.what() << '\n';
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
