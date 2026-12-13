#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQuickWindow>
#include <QTimer>
#include <QImage>
#include <QDebug>
#include <qqml.h>
#include "GpuFiberItem.h"
int main(int argc,char** argv){
 QGuiApplication app(argc,argv);qmlRegisterType<GpuFiberItem>("GigaForge.Experimental",1,0,"GpuFiberItem");QQmlApplicationEngine engine;
 engine.load(QUrl(QStringLiteral("qrc:/SingularityPreview.qml")));if(engine.rootObjects().isEmpty())return 1;
 auto* window=qobject_cast<QQuickWindow*>(engine.rootObjects().first());auto args=app.arguments();
 if(args.contains("--aurora")&&window)window->setProperty("previewPrism",false);
 const int pos=args.indexOf("--capture");
 if(pos>=0){if(!window||pos+1>=args.size())return 2;const auto path=args.at(pos+1);QTimer::singleShot(1800,window,[window,path,&app]{const QImage shot=window->grabWindow();if(shot.isNull()||!shot.save(path)){qWarning()<<"Capture failed";app.exit(3);}else{qInfo()<<"Saved"<<path;app.exit(0);}});}
 return app.exec();
}
