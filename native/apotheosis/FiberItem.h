#pragma once
#include <QQuickItem>
#include <QVariant>
#include "FiberMesh.h"
class FiberItem : public QQuickItem {
 Q_OBJECT
 Q_PROPERTY(QVariantList routes READ routes WRITE setRoutes NOTIFY changed)
 Q_PROPERTY(qreal phase READ phase WRITE setPhase NOTIFY changed)
 Q_PROPERTY(bool prism READ prism WRITE setPrism NOTIFY changed)
 Q_PROPERTY(int fibers READ fibers WRITE setFibers NOTIFY changed)
 Q_PROPERTY(qreal intensity READ intensity WRITE setIntensity NOTIFY changed)
 Q_PROPERTY(qreal silk READ silk WRITE setSilk NOTIFY changed)
 Q_PROPERTY(qreal bloom READ bloom WRITE setBloom NOTIFY changed)
public:
 explicit FiberItem(QQuickItem* parent=nullptr);
 qreal phase()const{return config.phase;} bool prism()const{return config.prism;} int fibers()const{return config.fibers;} qreal intensity()const{return config.intensity;} qreal silk()const{return config.silk;} qreal bloom()const{return config.bloom;}
 QVariantList routes() const { return routeInput; }
 void setRoutes(const QVariantList&);
 void setPhase(qreal);void setPrism(bool);void setFibers(int);void setIntensity(qreal);void setSilk(qreal);void setBloom(qreal);
signals: void changed();
protected: QSGNode* updatePaintNode(QSGNode*,UpdatePaintNodeData*) override;
protected: gf::Config config; QVariantList routeInput; std::vector<gf::Route> routeData; std::uint64_t routeRevision=0;
};
