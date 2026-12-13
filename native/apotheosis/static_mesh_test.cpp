#include "StaticFiberMesh.h"
#include "FrameGovernor.h"
#include <iostream>
#include <cstring>
#include <stdexcept>
void check(bool b){if(!b)throw std::runtime_error("invariant failed");}
int main(){gf::Config c;auto routes=gf::fixture();auto a=gf::staticMesh(routes,c);check(!a.empty()&&a.size()%3==0);for(auto v:a){check(std::isfinite(v.x)&&std::isfinite(v.y)&&v.u>=0&&v.u<=1&&std::abs(v.across)<=1&&v.alpha>=0&&v.alpha<=1);check(std::abs(v.nx*v.nx+v.ny*v.ny-1)<.001);}
 c.phase=5;c.prism=true;c.bloom=0;c.silk=0;c.intensity=.3;auto b=gf::staticMesh(routes,c);check(a.size()==b.size()&&std::memcmp(a.data(),b.data(),a.size()*sizeof(gf::StaticVertex))==0);
 c.fibers=12;auto low=gf::staticMesh(routes,c);check(low.size()<a.size());c.width=0;check(gf::staticMesh(routes,c).empty());
 gf::FrameGovernor g;for(int i=0;i<100;++i)g.observe(32);check(g.tier==3);for(int i=0;i<500;++i)g.observe(16);check(g.tier==0);g.observe(500);check(g.tier==0);
 std::cout<<"{\"status\":\"PASS\",\"staticVertices\":"<<a.size()<<",\"lowVertices\":"<<low.size()<<",\"staticBytes\":"<<a.size()*sizeof(gf::StaticVertex)<<",\"phaseChangeGeometryBytes\":0,\"scope\":\"static mesh and governor, not Qt\"}\n";
}
