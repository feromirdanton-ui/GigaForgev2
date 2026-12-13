#include "IndexedFiberMesh.h"
#include <cstring>
#include <iostream>
#include <stdexcept>
void check(bool b){if(!b)throw std::runtime_error("indexed invariant");}
int main(){gf::Config c;auto routes=gf::fixture();auto orig=gf::staticMesh(routes,c);auto a=gf::indexedMesh(routes,c);
check(a.indices.size()==orig.size());for(size_t i=0;i<orig.size();++i){check(a.indices[i]<a.vertices.size());check(!std::memcmp(&orig[i],&a.vertices[a.indices[i]],sizeof(gf::StaticVertex)));}
const auto bytes=a.vertices.size()*sizeof(gf::StaticVertex)+a.indices.size()*sizeof(uint32_t);check(bytes<orig.size()*sizeof(gf::StaticVertex));
c.phase=4;c.prism=true;c.bloom=0;c.silk=0;c.intensity=.2;auto b=gf::indexedMesh(routes,c);check(a.indices==b.indices&&a.vertices.size()==b.vertices.size()&&!std::memcmp(a.vertices.data(),b.vertices.data(),a.vertices.size()*sizeof(gf::StaticVertex)));
c.fibers=48;c.steps=170;auto copy=routes;routes.insert(routes.end(),copy.begin(),copy.end());auto big=gf::indexedMesh(routes,c);check(big.vertices.size()>65535);for(auto i:big.indices)check(i<big.vertices.size());c.width=0;check(gf::indexedMesh(routes,c).indices.empty());
std::cout<<"{\"status\":\"PASS\",\"r7Vertices\":"<<orig.size()<<",\"uniqueVertices\":"<<a.vertices.size()<<",\"indices\":"<<a.indices.size()<<",\"r7Bytes\":"<<orig.size()*sizeof(gf::StaticVertex)<<",\"r8Bytes\":"<<bytes<<",\"exactTriangleOrder\":true,\"phaseInvariant\":true,\"largeMeshVertices\":"<<big.vertices.size()<<"}\n";
}