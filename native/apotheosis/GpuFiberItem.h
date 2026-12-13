#pragma once
#include "FiberItem.h"
#include "FrameGovernor.h"
#include <array>
class GpuFiberItem : public FiberItem {
 Q_OBJECT
 Q_PROPERTY(int tier READ tier NOTIFY budgetChanged)
 Q_PROPERTY(bool adaptive READ adaptive WRITE setAdaptive NOTIFY budgetChanged)
public:
 explicit GpuFiberItem(QQuickItem* p=nullptr):FiberItem(p){}
 int tier()const{return governor.tier;} bool adaptive()const{return enabled;}
 void setAdaptive(bool v){if(enabled==v)return;enabled=v;governor.reset();emit budgetChanged();update();}
 Q_INVOKABLE void observeFrame(qreal ms){if(!enabled)return;int prev=tier();governor.observe(float(ms));if(prev!=tier()){emit budgetChanged();update();}}
 Q_INVOKABLE void resetBudget(){governor.reset();emit budgetChanged();update();}
 // Caller drives progress explicitly from a validated runtime event; no autonomous fake activity.
 Q_INVOKABLE bool setEnergyPulses(const QVariantList& values){
  if(values.size()!=int(routeData.size()))return false;
  std::array<float,12> next;next.fill(-1.f);
  for(int i=0;i<values.size();++i){bool ok=false;double x=values[i].toDouble(&ok);if(!ok||!std::isfinite(x)||(x!=-1&&(x<0||x>1)))return false;next[i]=float(x);}
  pulseRevision=routeRevision;pulses=next;update();return true;
 }
 Q_INVOKABLE bool setEnergyPulse(int route,qreal progress){if(route<0||size_t(route)>=routeData.size()||!std::isfinite(progress)||progress<0||progress>1)return false;pulses.fill(-1);pulseRevision=routeRevision;pulses[route]=float(progress);update();return true;}
 Q_INVOKABLE void clearEnergyPulse(){pulses.fill(-1);update();}
signals: void budgetChanged();
protected: QSGNode* updatePaintNode(QSGNode*,UpdatePaintNodeData*) override;
private: gf::FrameGovernor governor; bool enabled=true; std::array<float,12> pulses{-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1}; std::uint64_t pulseRevision=0;
};
