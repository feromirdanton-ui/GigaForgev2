#include "FiberItem.h"
#include <QSGGeometryNode>
#include <QSGVertexColorMaterial>
#include <QVariantMap>
FiberItem::FiberItem(QQuickItem* p):QQuickItem(p){setFlag(ItemHasContents,true);connect(this,&QQuickItem::widthChanged,this,[this]{update();});connect(this,&QQuickItem::heightChanged,this,[this]{update();});}
void FiberItem::setRoutes(const QVariantList& input){
 if(input==routeInput)return;
 std::vector<gf::Route> parsed;QVariantList accepted;
 for(const auto& item:input){if(parsed.size()>=12)break;const auto map=item.toMap();const auto points=map.value("points").toList();if(points.size()<2||points.size()>32)continue;gf::Route route;bool valid=true;
 for(const auto& pt:points){auto xy=pt.toList();if(xy.size()!=2){valid=false;break;}bool okX=false,okY=false;double x=xy[0].toDouble(&okX),y=xy[1].toDouble(&okY);if(!okX||!okY||!std::isfinite(x)||!std::isfinite(y)||std::abs(x)>2||std::abs(y)>2){valid=false;break;}route.control.push_back({float(x),float(y)});}
 bool okW=false,okA=false;double w=map.value("width",25).toDouble(&okW),a=map.value("opacity",.6).toDouble(&okA);if(!valid||!okW||!okA||!std::isfinite(w)||!std::isfinite(a)||w<=0||w>200||a<=0||a>1)continue;route.width=float(w);route.opacity=float(a);parsed.push_back(std::move(route));accepted.push_back(item);
 }routeInput=accepted;routeData=std::move(parsed);++routeRevision;emit changed();update();
}
#define SETTER(Name,field,Type,Value) void FiberItem::set##Name(Type v){auto next=(Value);if(config.field==next)return;config.field=next;emit changed();update();}
SETTER(Phase,phase,qreal,float(std::isfinite(v)?v:0))
SETTER(Prism,prism,bool,v)
SETTER(Fibers,fibers,int,std::clamp(v,3,48))
SETTER(Intensity,intensity,qreal,float(std::clamp(std::isfinite(v)?v:0.,0.,1.5)))
SETTER(Silk,silk,qreal,float(std::clamp(std::isfinite(v)?v:0.,0.,1.)))
SETTER(Bloom,bloom,qreal,float(std::clamp(std::isfinite(v)?v:0.,0.,1.)))
#undef SETTER
QSGNode* FiberItem::updatePaintNode(QSGNode* old,UpdatePaintNodeData*){
 auto* node=static_cast<QSGGeometryNode*>(old);auto c=config;c.width=float(width());c.height=float(height());auto mesh=gf::build(routeData,c);if(mesh.empty()){delete node;return nullptr;}
 if(!node){node=new QSGGeometryNode;auto* geometry=new QSGGeometry(QSGGeometry::defaultAttributes_ColoredPoint2D(),0);geometry->setDrawingMode(QSGGeometry::DrawTriangles);geometry->setVertexDataPattern(QSGGeometry::DynamicPattern);node->setGeometry(geometry);node->setFlag(QSGNode::OwnsGeometry);auto* material=new QSGVertexColorMaterial;material->setFlag(QSGMaterial::Blending,true);node->setMaterial(material);node->setFlag(QSGNode::OwnsMaterial);}
 auto* geometry=node->geometry();if(geometry->vertexCount()!=int(mesh.size()))geometry->allocate(int(mesh.size()));auto* vertices=geometry->vertexDataAsColoredPoint2D();for(size_t i=0;i<mesh.size();++i){const auto& v=mesh[i];vertices[i].set(v.x,v.y,v.r,v.g,v.b,v.a);}geometry->markVertexDataDirty();node->markDirty(QSGNode::DirtyGeometry);return node;
}
