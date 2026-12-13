"""Optional native smoke test for the new QML component."""
from pathlib import Path
import os
import pytest
_APP=None

def test_sapientia_component_load():
    global _APP
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
    from PySide6.QtCore import QUrl,QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlPropertyMap
    _APP=QGuiApplication.instance() or QGuiApplication([])
    engine=QQmlEngine();bridge=QQmlPropertyMap()
    for key,value in {'appearanceTheme':'jubilee','isLightTheme':False,'density':'compact','running':False,'sapientiaBusy':False,'sapientiaResult':{'rows':[]}}.items():bridge.insert(key,value)
    engine.rootContext().setContextProperty('bridge',bridge)
    directory=Path(__file__).parents[1]/'gigaforge/desktop/qml'
    source=f'''import QtQuick
import QtQuick.Controls
import "{directory.as_uri()}" as Components
ApplicationWindow {{ id:win; width:1024; height:740; visible:true; property string lang:"ru"; property real textScale:1; Components.SapientiaPage {{ objectName:"sapientia"; anchors.fill:parent; host:win }} }}'''
    component=QQmlComponent(engine);component.setData(source.encode(),QUrl.fromLocalFile(str(directory/'sapientia_smoke.qml')))
    window=component.create();assert window is not None,'\n'.join(e.toString() for e in component.errors())
    page=window.findChild(QObject,'sapientia');assert page is not None
    page.setProperty('history',True);_APP.processEvents();assert page.property('history')
    window.deleteLater();_APP.processEvents()
