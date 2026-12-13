#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <qqml.h>
#include "FiberItem.h"
int main(int argc,char** argv){QGuiApplication app(argc,argv);qmlRegisterType<FiberItem>("GigaForge.Experimental",1,0,"FiberItem");QQmlApplicationEngine engine;engine.load(QUrl(QStringLiteral("qrc:/QuantumPreview.qml")));if(engine.rootObjects().isEmpty())return 1;return app.exec();}
