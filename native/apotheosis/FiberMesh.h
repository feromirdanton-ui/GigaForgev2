#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>
namespace gf {
struct Point { float x=0,y=0; Point operator+(Point b) const {return {x+b.x,y+b.y};} Point operator-(Point b) const {return {x-b.x,y-b.y};} Point operator*(float s) const {return {x*s,y*s};} };
struct Color {float r,g,b;};
struct Vertex {float x,y; std::uint8_t r,g,b,a;};
using Path=std::vector<Point>;
struct Route {Path control; float width=25, opacity=.6f;}; // positions normalized, width in logical pixels
struct Config {float width=1540,height=900,phase=0,intensity=1,silk=.8f,bloom=.8f; int fibers=29,steps=108; bool prism=false;};
inline float sat(float x){return std::clamp(x,0.f,1.f);}
inline Point unit(Point p){float l=std::hypot(p.x,p.y);return l>1e-5f?p*(1.f/l):Point{1,0};}
inline Point catmull(Point a,Point b,Point c,Point d,float t){return (b*2+(c-a)*t+(a*2-b*5+c*4-d)*(t*t)+(b*3-a-c*3+d)*(t*t*t))*.5f;}
inline Point pathAt(const Path &p,float u){const int n=int(p.size());const float k=sat(u)*(n-1);int i=std::min(n-2,int(k));return catmull(p[std::max(0,i-1)],p[i],p[i+1],p[std::min(n-1,i+2)],k-i);}
inline Color palette(float u,bool prism){constexpr Color a[]={{.145f,.973f,.784f},{.42f,1,.60f},{.14f,.74f,1},{.51f,.46f,1},{.85f,.54f,1}};constexpr Color b[]={{1,.31f,.43f},{1,.67f,.28f},{1,.91f,.45f},{.33f,.96f,.63f},{.21f,.81f,1},{.57f,.45f,1},{.98f,.45f,.85f}};const Color* c=prism?b:a;const int n=prism?7:5;float x=sat(u)*(n-1);int i=std::min(n-2,int(x));float t=x-i;return {c[i].r*(1-t)+c[i+1].r*t,c[i].g*(1-t)+c[i+1].g*t,c[i].b*(1-t)+c[i+1].b*t};}
inline Vertex vertex(Point p,Color c,float opacity){const float a=sat(opacity);auto byte=[](float x){return std::uint8_t(std::lround(sat(x)*255));};return {p.x,p.y,byte(c.r*a),byte(c.g*a),byte(c.b*a),byte(a)};}
inline void quad(std::vector<Vertex>& out,Vertex a,Vertex b,Vertex c,Vertex d){out.insert(out.end(),{a,b,c,a,c,d});}
inline void strip(std::vector<Vertex>& out,const Path &p,const std::vector<Color>& colors,float width,float alpha){if(width<=0||alpha<=0||p.size()<2)return;std::vector<Point> normal(p.size());for(size_t i=0;i<p.size();++i){auto t=unit(p[std::min(i+1,p.size()-1)]-p[i?i-1:0]);normal[i]={-t.y*width*.5f,t.x*width*.5f};}for(size_t i=1;i<p.size();++i){quad(out,vertex(p[i-1]+normal[i-1],colors[i-1],alpha),vertex(p[i-1]-normal[i-1],colors[i-1],alpha),vertex(p[i]-normal[i],colors[i],alpha),vertex(p[i]+normal[i],colors[i],alpha));}}
inline std::vector<Vertex> build(const std::vector<Route>& routes,Config c){
 std::vector<Vertex> out;if(!std::isfinite(c.width)||!std::isfinite(c.height)||!std::isfinite(c.phase)||!std::isfinite(c.intensity)||!std::isfinite(c.silk)||!std::isfinite(c.bloom)||c.width<=0||c.height<=0||c.intensity<=0)return out;
 c.fibers=std::clamp(c.fibers,3,48);c.steps=std::clamp(c.steps,12,170);c.phase=std::fmod(c.phase,10000.f);constexpr float pi=3.14159265358979f;
 for(size_t r=0;r<std::min<size_t>(routes.size(),12);++r){const auto& route=routes[r];if(route.control.size()<2||route.control.size()>32||!std::isfinite(route.width)||!std::isfinite(route.opacity)||route.width<=0||route.opacity<=0)continue;Path control;bool valid=true;for(auto p:route.control){if(!std::isfinite(p.x)||!std::isfinite(p.y)||std::abs(p.x)>2||std::abs(p.y)>2){valid=false;break;}control.push_back({p.x*c.width,p.y*c.height});}if(!valid)continue;float length=0;for(size_t i=1;i<control.size();++i)length+=std::hypot(control[i].x-control[i-1].x,control[i].y-control[i-1].y);if(length<.1f)continue;const int n=std::clamp(int(length/7),12,c.steps);std::vector<Point> base(n+1),normal(n+1);std::vector<Color> colors(n+1);std::vector<float> envelope(n+1),twist(n+1);for(int j=0;j<=n;++j){float u=float(j)/n;base[j]=pathAt(control,u);colors[j]=palette(u,c.prism);envelope[j]=.22f+.78f*std::sin(pi*u);twist[j]=.32f+std::cos(u*12.7f+float(r)*.8f+c.phase*.32f);}
 for(int j=0;j<=n;++j){auto t=unit(base[std::min(n,j+1)]-base[std::max(0,j-1)]);normal[j]={-t.y,t.x};}
 std::vector<Path> paths(c.fibers,Path(n+1));for(int f=0;f<c.fibers;++f){float v=2.f*f/(c.fibers-1)-1;for(int j=0;j<=n;++j){float u=float(j)/n;float d=route.width*envelope[j]*(v*twist[j]+.20f*std::sin(u*18+v*2+c.phase*.6f)+.14f*v*std::abs(v)*std::sin(pi*u));paths[f][j]=base[j]+normal[j]*d;}}
 const float alpha=sat(route.opacity*c.intensity); // premultiplied RGBA, source-over blending
 // Broad translucent strips behind the crisp fibers. Geometry is shared.
 if(c.bloom>0)for(int f=0;f<c.fibers;f+=std::max(1,c.fibers/5))strip(out,paths[f],colors,7,alpha*.10f*sat(c.bloom));
 if(c.silk>0)for(int f=0;f<c.fibers-1;f+=3)for(int j=1;j<=n;++j){auto a=paths[f][j-1],b=paths[f+1][j-1],d=paths[f][j],e=paths[f+1][j];auto normal0=normal[j-1],normal1=normal[j];float w0=(b.x-a.x)*normal0.x+(b.y-a.y)*normal0.y,w1=(e.x-d.x)*normal1.x+(e.y-d.y)*normal1.y;float light=.06f+.05f*sat(std::abs(w0+w1)/5);float al=alpha*light*sat(c.silk);if(w0*w1<0){float t=w0/(w0-w1);Point q=(a+(d-a)*t+b+(e-b)*t)*.5f;Color col=colors[j];out.insert(out.end(),{vertex(a,colors[j-1],al),vertex(b,colors[j-1],al),vertex(q,col,al),vertex(q,col,al),vertex(e,col,al),vertex(d,col,al)});}else quad(out,vertex(a,colors[j-1],al),vertex(b,colors[j-1],al),vertex(e,colors[j],al),vertex(d,colors[j],al));}
 for(int f=0;f<c.fibers;++f){bool hot=f%7==0||f==c.fibers/2;strip(out,paths[f],colors,hot?1.15f:.65f,alpha*(hot?.80f:.42f));}
 }
 return out;
}
inline std::vector<Route> fixture(){return {{{{.16f,.19f},{.27f,.10f},{.39f,.20f},{.50f,.12f},{.62f,.19f},{.79f,.12f}},34,.75f},{{{.16f,.20f},{.15f,.34f},{.17f,.49f},{.15f,.67f},{.16f,.84f}},19,.50f},{{{.16f,.84f},{.30f,.81f},{.43f,.86f},{.58f,.81f},{.79f,.85f}},27,.65f},{{{.80f,.17f},{.78f,.36f},{.81f,.54f},{.78f,.73f},{.80f,.87f}},20,.5f}};}
}
