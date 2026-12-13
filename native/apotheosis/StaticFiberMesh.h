#pragma once
#include "FiberMesh.h"
namespace gf {
// Fixed vertex attributes, independent of phase, colour, and optical gain.
struct StaticVertex {float x,y,nx,ny,u,across,width,seed,offset,alpha,kind,edge;};
static_assert(sizeof(StaticVertex)==48,"vertex layout");
inline std::vector<StaticVertex> staticMesh(const std::vector<Route>& routes, Config c){
 std::vector<StaticVertex> out;
 if(!std::isfinite(c.width)||!std::isfinite(c.height)||c.width<=0||c.height<=0||c.width>32768||c.height>32768)return out;
 c.fibers=std::clamp(c.fibers,3,48);c.steps=std::clamp(c.steps,12,170);
 for(size_t r=0;r<std::min<size_t>(12,routes.size());++r){
  const auto& route=routes[r];if(route.control.size()<2||route.control.size()>32||!std::isfinite(route.width)||!std::isfinite(route.opacity)||route.width<=0||route.width>200||route.opacity<=0||route.opacity>1)continue;
  Path p;bool valid=true;for(auto q:route.control){if(!std::isfinite(q.x)||!std::isfinite(q.y)||std::abs(q.x)>2||std::abs(q.y)>2){valid=false;break;}p.push_back({q.x*c.width,q.y*c.height});}if(!valid)continue;
  float len=0;for(size_t i=1;i<p.size();++i)len+=std::hypot(p[i].x-p[i-1].x,p[i].y-p[i-1].y);if(len<.1f)continue;
  int n=std::clamp(int(len/7),12,c.steps);Path base(n+1),normal(n+1);for(int j=0;j<=n;++j)base[j]=pathAt(p,float(j)/n);
  for(int j=0;j<=n;++j){auto t=unit(base[std::min(n,j+1)]-base[std::max(0,j-1)]);normal[j]={-t.y,t.x};}
  auto v=[&](int j,float f,float offset,float alpha,float kind,float edge){auto q=base[j],z=normal[j];return StaticVertex{q.x,q.y,z.x,z.y,float(j)/n,f,route.width,float(r),offset,alpha*route.opacity,kind,edge};};
  auto quad=[&](StaticVertex a,StaticVertex b,StaticVertex cc,StaticVertex d){out.insert(out.end(),{a,b,cc,a,cc,d});};
  auto band=[&](float f,float half,float a,float kind){for(int j=1;j<=n;++j)quad(v(j-1,f,-half,a,kind,-1),v(j-1,f,half,a,kind,1),v(j,f,half,a,kind,1),v(j,f,-half,a,kind,-1));};
  // Far and near analytic glow. Alpha is evaluated in the fragment shader.
  for(int f=0;f<c.fibers;f+=std::max(1,c.fibers/5)){float a=2.f*f/(c.fibers-1)-1;band(a,11,.17f,2);band(a,3.8f,.25f,2);}
  for(int f=0;f<c.fibers-1;f+=2){float a=2.f*f/(c.fibers-1)-1,b=2.f*(f+1)/(c.fibers-1)-1;for(int j=1;j<=n;++j)quad(v(j-1,a,0,.19f,1,-1),v(j-1,b,0,.19f,1,1),v(j,b,0,.19f,1,1),v(j,a,0,.19f,1,-1));}
  for(int f=0;f<c.fibers;++f){bool hot=f%7==0||f==c.fibers/2;band(2.f*f/(c.fibers-1)-1,hot?1.05f:.72f,hot?.94f:.58f,0);}
 }
 return out;
}
}
