#include "FiberMesh.h"
#include <cassert>
#include <iostream>
#include <limits>
#include <stdexcept>
void check(bool v){if(!v)throw std::runtime_error("mesh invariant failed");}
int main(){gf::Config c;auto r=gf::fixture();auto a=gf::build(r,c);check(!a.empty()&&a.size()%3==0);for(auto v:a){check(std::isfinite(v.x)&&std::isfinite(v.y));check(v.r<=v.a&&v.g<=v.a&&v.b<=v.a);}c.bloom=0;c.silk=0;auto b=gf::build(r,c);check(b.size()<a.size()&&!b.empty());c.fibers=12;auto low=gf::build(r,c);check(low.size()<b.size());c.phase=3;auto moving=gf::build(r,c);check(low.size()==moving.size()&&std::abs(low[10].x-moving[10].x)+std::abs(low[10].y-moving[10].y)>.001);c.prism=true;auto prism=gf::build(r,c);check(prism[0].r!=moving[0].r);c.intensity=0;check(gf::build(r,c).empty());c.intensity=1;c.width=0;check(gf::build(r,c).empty());c.width=1540;c.phase=std::numeric_limits<float>::quiet_NaN();check(gf::build(r,c).empty());std::cout<<"{\"status\":\"PASS\",\"fullVertices\":"<<a.size()<<",\"fibersOnlyVertices\":"<<b.size()<<",\"reducedFibersVertices\":"<<low.size()<<",\"scope\":\"CPU mesh, no Qt\"}\n";}
