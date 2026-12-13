"""Optional native smoke check, independent of provider credentials."""
from pathlib import Path
import os
import pytest

_APP = None
QML_DIR = Path(__file__).parents[1] / 'gigaforge' / 'desktop' / 'qml'


def test_synapse_popup_loads_and_selects_tabs():
    global _APP
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
    from PySide6.QtCore import QUrl, QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine, QQmlComponent, QQmlPropertyMap
    _APP = QGuiApplication.instance() or QGuiApplication([])
    engine=QQmlEngine()
    bridge=QQmlPropertyMap()
    for key,value in {
        'appearanceTheme':'jubilee','isLightTheme':False,'density':'compact','motionEnabled':False,
        'files':[{'path':'src/Main.qml','name':'Main.qml'}], 'researchLibrary':[], 'researchTopics':[],
        'attachments':[], 'attachmentLimit':8, 'attachmentPolicy':{'bytes':262144,'perFile':6000,'total':20000,'suffixes':['.qml']},
        'openPath':'src/Main.qml','running':False,'events':[], 'mode':'chat', 'synapseObservation':{'known':False},
    }.items(): bridge.insert(key,value)
    engine.rootContext().setContextProperty('bridge',bridge)
    source=f'''import QtQuick
import QtQuick.Controls
import "{QML_DIR.as_uri()}" as Components
ApplicationWindow {{
    id: win; width: 1024; height: 740; visible: true
    property string lang: "ru"
    property real textScale: 1.0
    property bool synapseEditorDirty: false
    Components.SynapseDock {{ objectName: "synapseDock"; host: win }}
}}'''
    component=QQmlComponent(engine)
    component.setData(source.encode(),QUrl.fromLocalFile(str(QML_DIR/'synapse_smoke.qml')))
    window=component.create()
    assert window is not None, '\n'.join(e.toString() for e in component.errors())
    dock=window.findChild(QObject,'synapseDock'); assert dock is not None
    dock.setProperty('visible',True); _APP.processEvents()
    assert dock.property('visible')
    for section in range(4):
        dock.setProperty('section',section); _APP.processEvents()
        assert dock.property('section')==section
    dock.setProperty('visible',False); window.deleteLater();_APP.processEvents()
