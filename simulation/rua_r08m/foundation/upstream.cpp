// Small local ABI for the installed Orocos KDL and ROS Humble OMPL.
// No ROS node, controller, device access or world model. The caller supplies
// the kinematics and the ORIGINAL clearance, bounds and payload checks.
#include <algorithm>
#include <cmath>
#include <mutex>
#include <kdl/chainfksolverpos_recursive.hpp>
#include <kdl/chainiksolverpos_lma.hpp>
#include <ompl/base/spaces/RealVectorStateSpace.h>
#include <ompl/geometric/SimpleSetup.h>
#include <ompl/geometric/PathSimplifier.h>
#include <ompl/geometric/planners/rrt/RRTConnect.h>
#include <ompl/util/RandomNumbers.h>

using namespace KDL;
namespace ob = ompl::base;
namespace og = ompl::geometric;

static Frame frame(const double* x) {
    return Frame(Rotation(x[0],x[1],x[2],x[4],x[5],x[6],x[8],x[9],x[10]),
                 Vector(x[3],x[7],x[11]));
}

// A spatial revolute joint rotates about its own axis through an anchor in
// the zero-posture base frame. The last fixed segment is zero-posture TCP.
extern "C" int solve7(const double* axes, const double* home, const double* goal,
                      const double* seeds, int count, double* fk, double* q, int* info) {
    try {
        Chain chain;
        for (int j=0;j<7;++j) {
            auto a=axes+6*j;
            chain.addSegment(Segment(Joint(Vector(a[0],a[1],a[2]),
                                           Vector(a[3],a[4],a[5]),Joint::RotAxis)));
        }
        chain.addSegment(Segment(Joint(Joint::Fixed),frame(home)));
        ChainFkSolverPos_recursive forward(chain);
        Eigen::Matrix<double,6,1> weight;
        weight << 1, 1, 1, .16, .16, .16;
        ChainIkSolverPos_LMA ik(chain,weight,1e-8);
        JntArray start(7), result(7);
        for (int i=0;i<count;++i) {
            for (int j=0;j<7;++j) start(j)=seeds[i*7+j];
            Frame f;
            if (forward.JntToCart(start,f)<0) return -2;
            for (int j=0;j<3;++j) {
                for (int k=0;k<3;++k) fk[12*i+4*j+k]=f.M(j,k);
                fk[12*i+4*j+3]=f.p(j);
            }
            info[i]=ik.CartToJnt(start,frame(goal),result);
            for (int j=0;j<7;++j) q[7*i+j]=result(j);
        }
        return 0;
    } catch (...) { return -1; }
}

using Valid = int (*)(const double*);
using Point = void (*)(const double*);
extern "C" int connect7(const double* limits,const double* a,const double* b,
                        double seconds,Valid valid,Point emit,unsigned seed) {
    try {
        static std::once_flag seed_once;
        std::call_once(seed_once,[seed]{ompl::RNG::setSeed(seed);});
        auto space=std::make_shared<ob::RealVectorStateSpace>(7);
        ob::RealVectorBounds bounds(7);
        for (int j=0;j<7;++j) {
            bounds.setLow(j,limits[2*j]);
            bounds.setHigh(j,limits[2*j+1]);
        }
        space->setBounds(bounds);
        og::SimpleSetup ss(space);
        ob::ScopedState<> start(space),goal(space);
        for(int j=0;j<7;++j){start[j]=a[j]; goal[j]=b[j];}
        auto ptr=[](const ob::State* st){return st->as<ob::RealVectorStateSpace::StateType>()->values;};
        ss.setStateValidityChecker([&](const ob::State* st){return valid(ptr(st))==1;});
        auto si=ss.getSpaceInformation();
        si->setStateValidityCheckingResolution(.012/space->getMaximumExtent());
        ss.setStartAndGoalStates(start,goal);
        auto algo=std::make_shared<og::RRTConnect>(si);
        algo->setRange(.14);
        ss.setPlanner(algo);
        ss.solve(seconds);
        if(!ss.haveExactSolutionPath()) return 0;
        og::PathSimplifier(si).reduceVertices(ss.getSolutionPath());
        for (const auto* st:ss.getSolutionPath().getStates()) emit(ptr(st));
        return 1;
    } catch (...) {return -1;}
}
