#pragma once
#include "IndexedFiberMesh.h"
namespace gf {
// No quantization of continuous attributes. Kind and edge are discrete.
struct CompactVertex {float x,y,nx,ny,u,across,width,seed,offset,alpha,code;};
static_assert(sizeof(CompactVertex)==44,"compact layout");
inline CompactVertex pack(const StaticVertex& v){return {v.x,v.y,v.nx,v.ny,v.u,v.across,v.width,v.seed,v.offset,v.alpha,2*v.kind+(v.edge>0?1.f:0.f)};}
inline StaticVertex unpack(const CompactVertex& v){float k=std::floor(v.code*.5f);return {v.x,v.y,v.nx,v.ny,v.u,v.across,v.width,v.seed,v.offset,v.alpha,k,v.code-2*k>.5f?1.f:-1.f};}
struct CompactMesh {std::vector<CompactVertex> vertices;std::vector<uint16_t> shortIndices;std::vector<uint32_t> longIndices;bool narrow()const{return longIndices.empty();}size_t indexCount()const{return narrow()?shortIndices.size():longIndices.size();}size_t bytes()const{return vertices.size()*sizeof(CompactVertex)+indexCount()*(narrow()?2:4);}};
// Direct generation: no temporary expanded/indexed mesh. Promote only on overflow.
inline CompactMesh compactMesh(const std::vector<Route>& routes,Config c){
 return buildIndexed<CompactMesh>(routes,c,[](StaticVertex v){return pack(v);},[](CompactMesh& m,uint32_t i){
  if(m.longIndices.empty()&&i>65535){m.longIndices.assign(m.shortIndices.begin(),m.shortIndices.end());std::vector<uint16_t>().swap(m.shortIndices);}
  if(m.longIndices.empty())m.shortIndices.push_back(static_cast<uint16_t>(i));else m.longIndices.push_back(i);
 });
}
}
