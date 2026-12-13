#include <QQmlExtensionPlugin>
#include <qqml.h>
#include "GpuFiberItem.h"

class ApotheosisPlugin final : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char* uri) override {
        qmlRegisterType<GpuFiberItem>(uri, 1, 0, "GpuFiberItem");
    }
};
#include "ApotheosisPlugin.moc"
