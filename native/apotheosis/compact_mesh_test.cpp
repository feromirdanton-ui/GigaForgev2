#include "CompactFiberMesh.h"
#include <cstring>
#include <iostream>
#include <stdexcept>
void check(bool x){if(!x)throw std::runtime_error("compact invariant");}
int main(){gf::Config c;auto r=gf::fixture();auto old=gf::indexedMesh(r,c);auto a=gf::compactMesh(r,c);check(a.narrow());check(a.indexCount()==old.indices.size());for(size_t i=0;i<a.vertices.size();++i){auto v=gf::unpack(a.vertices[i]);check(!memcmp(&v,&old.vertices[i],sizeof(v)));}for(size_t i=0;i<a.indexCount();++i)check(a.shortIndices[i]==old.indices[i]);c.phase=99;c.prism=true;c.bloom=0;auto b=gf::compactMesh(r,c);check(a.shortIndices==b.shortIndices&&!memcmp(a.vertices.data(),b.vertices.data(),a.vertices.size()*44));auto copy=r;r.insert(r.end(),copy.begin(),copy.end());c.fibers=48;c.steps=170;auto big=gf::compactMesh(r,c);check(!big.narrow());for(auto i:big.longIndices)check(i<big.vertices.size());std::cout<<"{\"status\":\"PASS\",\"vertices\":"<<a.vertices.size()<<",\"indices\":"<<a.indexCount()<<",\"r8Bytes\":"<<old.vertices.size()*48+old.indices.size()*4<<",\"r9Bytes\":"<<a.bytes()<<",\"exactAttributes\":true,\"largeVertices\":"<<big.vertices.size()<<",\"largeIndexBits\":32,\"phaseInvariant\":true}\n";}
