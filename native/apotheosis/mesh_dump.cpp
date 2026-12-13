#include "StaticFiberMesh.h"
#include <fstream>
int main(int argc,char** argv){if(argc!=2)return 1;auto mesh=gf::staticMesh(gf::fixture(),gf::Config{});std::ofstream f(argv[1],std::ios::binary);f.write(reinterpret_cast<const char*>(mesh.data()),mesh.size()*sizeof(gf::StaticVertex));return f?0:1;}
