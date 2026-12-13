#include "GpuFiberItem.h"
#include "CompactFiberMesh.h"
#include <QSGGeometryNode>
#include <QSGMaterial>
#include <QSGMaterialShader>
#include <QByteArray>
#include <QMatrix4x4>
#include <cstring>
#include <array>
namespace {
class Material;
class Shader final:public QSGMaterialShader {
public:Shader(){setShaderFileName(VertexStage,QStringLiteral(":/singularity/shaders/apotheosis.vert.qsb"));setShaderFileName(FragmentStage,QStringLiteral(":/singularity/shaders/apotheosis.frag.qsb"));}
 bool updateUniformData(RenderState& state,QSGMaterial* material,QSGMaterial*)override;
};
class Material final:public QSGMaterial {
public:std::array<float,3> dynamics{0,1,0};std::array<float,4> gains{1,1,0,0};std::array<float,12> pulses{-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1};
 Material(){setFlag(Blending,true);setFlag(RequiresFullMatrix,true);}
 QSGMaterialType* type()const override{static QSGMaterialType type;return &type;}
 QSGMaterialShader* createShader(QSGRendererInterface::RenderMode)const override{return new Shader;}
 int compare(const QSGMaterial* other)const override{auto* m=static_cast<const Material*>(other);if(dynamics<m->dynamics)return -1;if(m->dynamics<dynamics)return 1;if(gains<m->gains)return -1;if(m->gains<gains)return 1;if(pulses<m->pulses)return -1;if(m->pulses<pulses)return 1;return 0;}
};
bool Shader::updateUniformData(RenderState& state,QSGMaterial* m,QSGMaterial*){
 auto* b=state.uniformData();if(b->size()<144)return false;auto* mat=static_cast<Material*>(m);
 const QMatrix4x4 matrix=state.combinedMatrix();float dynamic[4]={float(state.opacity()),mat->dynamics[0],mat->dynamics[1],mat->dynamics[2]};
 std::memcpy(b->data(),matrix.constData(),64);std::memcpy(b->data()+64,dynamic,16);std::memcpy(b->data()+80,mat->gains.data(),16);std::memcpy(b->data()+96,mat->pulses.data(),48);return true;
}
const QSGGeometry::Attribute attrs[]={QSGGeometry::Attribute::create(0,2,QSGGeometry::FloatType,true),QSGGeometry::Attribute::create(1,2,QSGGeometry::FloatType),QSGGeometry::Attribute::create(2,4,QSGGeometry::FloatType),QSGGeometry::Attribute::create(3,3,QSGGeometry::FloatType)};
const QSGGeometry::AttributeSet attributes={4,sizeof(gf::CompactVertex),attrs};
class Node final:public QSGGeometryNode{public:std::uint64_t revision=~std::uint64_t(0);float w=-1,h=-1;int fibers=-1,steps=-1;};
}
QSGNode* GpuFiberItem::updatePaintNode(QSGNode* old,UpdatePaintNodeData*){
 auto* node=static_cast<Node*>(old);auto c=config;c.width=float(width());c.height=float(height());
 if(c.width<=0||c.height<=0||c.intensity<=0){delete node;return nullptr;}
 // First shed optical brightness, then geometry at the highest pressure.
 const int level=tier();if(level>=3){c.fibers=std::max(3,int(c.fibers*.72f));c.steps=std::max(12,int(c.steps*.8f));}
 const bool rebuild=!node||node->revision!=routeRevision||node->w!=c.width||node->h!=c.height||node->fibers!=c.fibers||node->steps!=c.steps;
 if(rebuild){auto mesh=gf::compactMesh(routeData,c);if(mesh.indexCount()==0){delete node;return nullptr;}
  const auto type=mesh.narrow()?QSGGeometry::UnsignedShortType:QSGGeometry::UnsignedIntType;
  if(node&&node->geometry()->indexType()!=type){delete node;node=nullptr;}
  if(!node){node=new Node;auto* g=new QSGGeometry(attributes,0,0,type);g->setDrawingMode(QSGGeometry::DrawTriangles);g->setVertexDataPattern(QSGGeometry::StaticPattern);g->setIndexDataPattern(QSGGeometry::StaticPattern);node->setGeometry(g);node->setFlag(QSGNode::OwnsGeometry);node->setMaterial(new Material);node->setFlag(QSGNode::OwnsMaterial);}
  auto* g=node->geometry();g->allocate(int(mesh.vertices.size()),int(mesh.indexCount()));std::memcpy(g->vertexData(),mesh.vertices.data(),mesh.vertices.size()*sizeof(gf::CompactVertex));if(mesh.narrow())std::memcpy(g->indexData(),mesh.shortIndices.data(),mesh.indexCount()*2);else std::memcpy(g->indexData(),mesh.longIndices.data(),mesh.indexCount()*4);g->markVertexDataDirty();g->markIndexDataDirty();node->markDirty(QSGNode::DirtyGeometry);node->revision=routeRevision;node->w=c.width;node->h=c.height;node->fibers=c.fibers;node->steps=c.steps;}
 auto* m=static_cast<Material*>(node->material());m->dynamics={c.phase,c.intensity,c.prism?1.f:0.f};m->gains={c.silk*(level>=2?.45f:1.f),c.bloom*(level>=1?.35f:1.f),1,0};if(pulseRevision==routeRevision)m->pulses=pulses;else m->pulses.fill(-1);node->markDirty(QSGNode::DirtyMaterial);return node;
}
