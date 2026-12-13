import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Universalis.js" as CanvasModel

Item {
    id: root
    property var host
    property var workspace
    property bool canvasActive: false
    property bool initialized: false
    Component.onCompleted: { initialized=true; if(canvasActive)reload() }
    property var dataModel: ({})
    property var rows: []
    property int revision: -1
    property string project: ""
    property string notice: ""
    property var snapshots: ({})
    property string pending: ""
    property bool singleColumn: false
    property bool ready: false
    readonly property bool en: host.lang === "en"
    readonly property var choices: CanvasModel.candidates(host&&host.intellectusPins?host.intellectusPins:[],rows)
    function tr(ru,english){return en?english:ru}
    function clearPreviews(){
        if(pending)bridge.cancelIntellectusPreview()
        pending=""; snapshots=({})
    }
    function reset(){clearPreviews(); rows=[]; revision=-1; project=""; notice=""; ready=false; singleColumn=false}
    function reload(){
        const r=bridge.universalisCanvas()
        if(!r.ok){reset();notice=r.error;return false}
        rows=r.rows;revision=r.revision;project=r.project;ready=true;notice="";return true
    }
    function commit(next){
        if(!ready)return false
        const r=bridge.universalisSaveCanvas(project,revision,next)
        if(!r.ok){const err=r.error;clearPreviews();reload();notice=err;return false}
        rows=r.rows;revision=r.revision;notice="";return true
    }
    function addReference(kind,id,title){
        if(!ready&&!reload())return false
        const r=CanvasModel.add(rows,{kind:kind,id:id,title:title})
        if(!r.ok){notice=tr("Холст вмещает четыре объекта.","Canvas holds four objects.");return false}
        return r.unchanged||commit(r.rows)
    }
    function discard(key){
        if(commit(CanvasModel.remove(rows,key))){
            if(pending===key){bridge.cancelIntellectusPreview();pending=""}
            const next=Object.assign({},snapshots);delete next[key];snapshots=next
        }
    }
    function read(row){
        if(bridge.intellectusPreviewBusy||pending)return
        pending=row.key
        if(!(row.kind==="file"?bridge.requestIntellectusPreview(row.id):bridge.requestUniversalisRecord(project,row.kind,row.id))){pending="";notice=tr("Предпросмотр занят.","Preview busy.")}
    }
    function status(row,obj){
        if(row.kind==="file")return row.id
        if(!obj)return tr("Запись недоступна · обновите данные","Record unavailable · refresh data")
        if(row.kind==="mission")return workspace.missionState(obj)+" · L"+obj.layer
        if(row.kind==="session")return workspace.sessionKind(obj)
        return obj.displayState+" · "+obj.review
    }
    function details(row,obj){
        if(!obj)return ""
        if(row.kind==="mission")return tr("Предпосылки: ","Prerequisites: ")+(obj.deps.map(id=>{const t=dataModel.tasks.find(x=>x.id===id);return t?t.title:id}).join(" · ")||tr("нет","none"))
        if(row.kind==="session")return obj.file||obj.page||""
        if(row.kind==="run")return tr("Миссия: ","Mission: ")+(((dataModel.tasks||[]).find(x=>x.id===obj.task)||{}).title || obj.task || "")
        return ""
    }
    onCanvasActiveChanged: {if(initialized){if(canvasActive)reload();else clearPreviews()}}
    Connections { target:bridge; function onIntellectusPreviewChanged(){
        if(!root.canvasActive||!root.pending||bridge.intellectusPreviewBusy)return
        const key=root.pending;root.pending=""
        const r=bridge.intellectusPreviewResult
        if(!root.rows.some(x=>x.key===key&&x.id===r.path))return
        const next=Object.assign({},root.snapshots);next[key]=r;root.snapshots=next
    } }
    ThemeTokens { id:theme; themeName:bridge.appearanceTheme; light:bridge.isLightTheme; compact:bridge.density==="compact" }
    component Sub: Label { color:theme.ink2; font.pixelSize:Math.round(12*(root.host.textScale||1)); textFormat:Text.PlainText; wrapMode:Text.Wrap }
    component Head: Label { color:theme.ink; font.bold:true; textFormat:Text.PlainText; font.pixelSize:Math.round(15*(root.host.textScale||1)); wrapMode:Text.Wrap }
    ColumnLayout {
        anchors.fill:parent; spacing:8
        RowLayout {
            Layout.fillWidth:true
            Head { Layout.fillWidth:true; text:"UNIVERSALIS · Living Canvas"; elide:Text.ElideRight; maximumLineCount:1 }
            Button { text:root.singleColumn?root.tr("Сетка","Grid"):root.tr("Столбец","Column"); onClicked:root.singleColumn=!root.singleColumn }
            Button { text:"↻"; Accessible.name:root.tr("Перечитать холст","Reload canvas"); onClicked:{root.clearPreviews();root.reload();workspace.refresh()} }
        }
        Sub { Layout.fillWidth:true; text:root.tr("До четырёх объектов рядом. Сохраняются ссылки и порядок, не содержимое файлов. ","Up to four objects side by side. References and order persist, not file contents. ")+root.rows.length+" / 4" }
        RowLayout {
            Layout.fillWidth:true
            ComboBox { id:picker; Layout.fillWidth:true; Layout.minimumWidth:0; model:root.choices; textRole:"title"; enabled:root.choices.length>0&&root.rows.length<4&&root.ready; displayText:root.rows.length>=4?root.tr("Холст заполнен","Canvas is full"):root.choices.length?currentText:root.tr("Закрепите материал или миссию","Pin a material or mission") }
            Button { text:root.tr("Добавить","Add"); enabled:picker.enabled&&picker.currentIndex>=0&&picker.currentIndex<root.choices.length; onClicked:{const r=root.choices[picker.currentIndex];root.addReference(r.kind,r.id,r.title)} }
        }
        Sub { Layout.fillWidth:true; visible:!!root.notice; text:root.notice }
        ScrollView {
            id:scroller; Layout.fillWidth:true; Layout.fillHeight:true; clip:true; contentWidth:availableWidth
            GridLayout {
                width:scroller.availableWidth; columns:CanvasModel.columns(width,root.rows.length,root.singleColumn); columnSpacing:8; rowSpacing:8
                Repeater {
                    model:root.rows
                    delegate:Rectangle {
                        id:card
                        required property var modelData
                        required property int index
                        readonly property var obj:CanvasModel.modelRow(modelData,root.dataModel)
                        readonly property var snap:root.snapshots[modelData.key]||({})
                        Layout.fillWidth:true; Layout.preferredWidth:1; Layout.minimumWidth:0; Layout.preferredHeight:modelData.kind==="file"?320:card.snap.kind==="text"?260:180
                        radius:theme.radius; color:theme.surface; border.color:theme.line
                        ColumnLayout {
                            anchors.fill:parent; anchors.margins:9; spacing:6
                            RowLayout {
                                Layout.fillWidth:true
                                Head { Layout.fillWidth:true; text:card.modelData.title; maximumLineCount:1; elide:Text.ElideMiddle }
                                Button { text:"←"; enabled:card.index>0; Accessible.name:root.tr("Переместить раньше","Move earlier"); onClicked:root.commit(CanvasModel.move(root.rows,card.modelData.key,-1)) }
                                Button { text:"→"; enabled:card.index<root.rows.length-1; Accessible.name:root.tr("Переместить позже","Move later"); onClicked:root.commit(CanvasModel.move(root.rows,card.modelData.key,1)) }
                                Button { text:"×"; Accessible.name:root.tr("Убрать с холста","Remove from canvas"); onClicked:root.discard(card.modelData.key) }
                            }
                            Sub { Layout.fillWidth:true; text:root.status(card.modelData,card.obj); maximumLineCount:2; elide:Text.ElideMiddle }
                            Sub { Layout.fillWidth:true; visible:card.modelData.kind!=="file"; text:root.details(card.modelData,card.obj); maximumLineCount:4; elide:Text.ElideRight }
                            Sub { Layout.fillWidth:true; visible:card.modelData.kind!=="run"; text:root.pending===card.modelData.key?root.tr("Чтение…","Reading…"):card.snap.ok?(card.modelData.kind==="file"?root.tr("Снимок с диска · ","Disk snapshot · "):root.tr("Сохранённая запись · ","Saved record · "))+card.snap.size+root.tr(" байт"," bytes")+(card.snap.truncated?root.tr(" · фрагмент"," · excerpt"):""):(card.snap.error||(card.modelData.kind==="file"?root.tr("Прочитайте файл явно.","Read the file explicitly."):root.tr("Откройте сохранённую инструкцию.","Read the saved instruction."))); maximumLineCount:2; elide:Text.ElideRight }
                            ScrollView { Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:0; visible:card.snap.kind==="text"; clip:true; TextArea { readOnly:true; selectByMouse:true; textFormat:TextEdit.PlainText; wrapMode:TextEdit.Wrap; font.family:theme.mono; font.pixelSize:12; text:card.snap.text||"" } }
                            Image { id:picture; Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:0; visible:card.snap.kind==="image"; source:visible?card.snap.source:""; fillMode:Image.PreserveAspectFit; cache:false; asynchronous:true }
                            Sub { Layout.fillWidth:true; visible:picture.visible&&picture.status===Image.Error; text:root.tr("Изображение не декодировано","Image decoding failed") }
                            Sub { Layout.fillWidth:true; visible:card.snap.kind==="metadata"||!!card.snap.previewNote; text:card.snap.reason||card.snap.previewNote||root.tr("Только метаданные","Metadata only"); maximumLineCount:2; elide:Text.ElideRight }
                            Item { Layout.fillHeight:true; visible:card.snap.kind!=="text"&&card.snap.kind!=="image" }
                            RowLayout {
                                Layout.fillWidth:true
                                Button { Layout.fillWidth:true; text:root.tr("Читать","Read"); visible:card.modelData.kind!=="run"; enabled:!bridge.intellectusPreviewBusy&&(card.modelData.kind==="file"||!!card.obj); onClicked:root.read(card.modelData) }
                                Button { Layout.fillWidth:true; text:root.tr("Открыть","Open"); enabled:card.modelData.kind==="file"||!!card.obj; onClicked:host.activateIntellectus(card.modelData) }
                                Button { Layout.fillWidth:true; text:root.tr("В контекст","Stage"); visible:card.modelData.kind==="file"; enabled:!bridge.running; onClicked:root.notice=bridge.attachProjectContext(card.modelData.id)?root.tr("Материал подготовлен, не отправлен.","Material staged, not sent."):bridge.statusText }
                            }
                        }
                    }
                }
            }
        }
    }
}
