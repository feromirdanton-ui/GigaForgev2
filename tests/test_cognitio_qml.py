"""Optional native component smoke test; requires PySide6 (no provider needed)."""
from pathlib import Path
import os
import pytest
_APP=None
QML_DIR=Path(__file__).parents[1]/'gigaforge/desktop/qml'


def test_cognitio_components_load():
    global _APP
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
    from PySide6.QtCore import QUrl,QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlPropertyMap
    _APP=QGuiApplication.instance() or QGuiApplication([])
    engine=QQmlEngine();bridge=QQmlPropertyMap()
    for key,value in {'appearanceTheme':'jubilee','isLightTheme':False,'density':'compact','projectName':'Test','activeSessionId':'chat','running':False,'attachments':[],'synapseDraftPending':False,'floatingDraftPending':False,'chatSessions':[]}.items():bridge.insert(key,value)
    engine.rootContext().setContextProperty('bridge',bridge)
    source=f'''import QtQuick
import QtQuick.Controls
import "{QML_DIR.as_uri()}" as Components
ApplicationWindow {{
 id: win; width: 1024; height: 740; visible: true
 property string lang: "ru"
 Components.CognitioDock {{ objectName: "library"; host: win }}
 Components.CognitioGraph {{ objectName: "graph"; width: 700; height: 208; source: "main.qml"; links: ({{topics:[{{id:"t1",query:"Topic"}}],related:["other.qml"]}}) }}
}}'''
    component=QQmlComponent(engine);component.setData(source.encode(),QUrl.fromLocalFile(str(QML_DIR/'cognitio_smoke.qml')))
    window=component.create();assert window is not None,'\n'.join(e.toString() for e in component.errors())
    dock=window.findChild(QObject,'library');graph=window.findChild(QObject,'graph');assert dock is not None and graph is not None
    dock.setProperty('visible',True);_APP.processEvents();assert dock.property('visible');assert graph.property('hiddenCount')==0
    dock.setProperty('visible',False);window.deleteLater();_APP.processEvents()
