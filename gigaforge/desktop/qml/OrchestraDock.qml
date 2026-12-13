import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: root
    property var host
    property var dataModel: ({tasks:[],runs:[],baselines:[],recommendations:[],revision:0})
    property bool loaded: false
    property string feedback: ""
    property string selectedTask: ""
    property string selectedRun: ""
    property string selectedBase: ""
    property var difference: ({})
    property int section: 0
    readonly property var mission: dataModel.tasks.find(t=>t.id===selectedTask) || null
    readonly property var receipt: dataModel.runs.find(t=>t.id===selectedRun) || null
    readonly property var base: dataModel.baselines.find(t=>t.id===selectedBase) || null
    readonly property var trace: receipt ? (receipt.trace || {}) : ({})
    function tr(ru,en) { return host.lang === "en" ? en : ru }
    function reload() {
        const r=bridge.orchestraView()
        loaded=r.ok
        if (!r.ok) { dataModel=({tasks:[],runs:[],baselines:[],recommendations:[],revision:0}); selectedTask="";selectedRun="";selectedBase="";difference=({});feedback=r.error; return }
        dataModel=r
        if (r.warning) feedback=r.warning
        if (!mission) selectedTask=r.recommendations.length?r.recommendations[0]:(r.tasks.length?r.tasks[0].id:"")
        if (!receipt) selectedRun=r.runs.length?r.runs[0].id:""
        if (!base) { selectedBase=r.baselines.length?r.baselines[0].id:""; difference=({}) }
    }
    function show(targetId,targetSection) { feedback=""; difference=({}); reload(); if(targetSection===0||targetSection===1) {section=targetSection; if(targetId) { if(targetSection===0) {selectedTask=dataModel.tasks.some(t=>t.id===targetId)?targetId:""; if(!selectedTask)feedback=tr("Миссия недоступна","Mission unavailable")} else {selectedRun=dataModel.runs.some(r=>r.id===targetId)?targetId:""; if(!selectedRun)feedback=tr("Запуск недоступен","Run unavailable")} }} open() }
    function result(r) { feedback=r.ok?tr("Сохранено локально","Saved locally"):r.error; if(r.ok)reload() }
    function diffMarkup(text) {
        return String(text||"").split("\n").map(function(line){
            const color=line.startsWith("+")&&!line.startsWith("+++")?(theme.light?"#17634F":"#83DFCA"):line.startsWith("-")&&!line.startsWith("---")?(theme.light?"#9C3347":"#F0A3AB"):String(theme.ink)
            const escaped=line.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")
            return '<span style="color:'+color+'">'+escaped+'</span>'
        }).join("\n")
    }
    function stateLabel(s) {
        const labels={running:tr("Выполняется","Running"),unconfirmed:tr("Исход неизвестен","Outcome unconfirmed"),ended:tr("Поток завершён","Stream ended"),runtime_error:tr("Ошибка runtime","Runtime error"),not_started:tr("Не запущено","Not started")}
        return labels[s] || s
    }
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(1100,parent.width-36)
    height: Math.min(740,parent.height-36)
    modal: true; focus: true; padding: 18
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: "#B0000812" }
    ThemeTokens { id: theme; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact" }
    palette.window: theme.plate; palette.base: theme.surface2; palette.text: theme.ink; palette.windowText: theme.ink; palette.button: theme.surface2; palette.buttonText: theme.ink; palette.highlight: theme.primaryDeep; palette.highlightedText: theme.ink
    font.family: theme.text; font.pixelSize: 13
    background: Rectangle { radius: theme.radius; color: theme.rail; border.color: theme.lineStrong }
    Timer { interval: 800; repeat: true; running: root.visible && bridge.running && root.dataModel.runs.some(r=>r.displayState==="running"); onTriggered: root.reload() }
    Connections { target: bridge; function onStateChanged() { if(root.visible && !bridge.running && root.dataModel.runs.some(r=>r.displayState==="running")) root.reload() } }
    contentItem: ColumnLayout {
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout { Layout.fillWidth: true; Label { text: "O R C H E S T R A"; color: theme.primaryDeep; font.bold: true; font.pixelSize: 16 } Label { text: root.tr("Исполнение · наблюдение · приёмка","Execution · observation · review"); color: theme.ink2 } }
            Button { text: root.tr("Обновить","Reload"); onClicked: root.reload() }
            Button { text: root.tr("Закрыть","Close"); onClicked: root.close() }
        }
        RowLayout {
            Layout.fillWidth: true
            Repeater { model: [root.tr("Запуск","Launch"),root.tr("Наблюдение / приёмка","Trace / review"),root.tr("Версии файлов","File versions"),root.tr("Граф плана","Plan graph")]
                Button { required property int index; required property string modelData; Layout.fillWidth: true; text:modelData; checkable:true; checked:root.section===index; onClicked:root.section=index }
            }
        }
        StackLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; currentIndex: root.section
            RowLayout {
                spacing: 12
                ColumnLayout {
                    Layout.preferredWidth: Math.min(300,root.width*0.35); Layout.fillHeight:true
                    Label { text: root.tr("Миссии OPUS · сначала готовые","OPUS missions · ready first"); color:theme.ink2; Layout.fillWidth:true; wrapMode:Text.Wrap }
                    ListView { Layout.fillWidth:true; Layout.fillHeight:true; clip:true; spacing:4; model:root.dataModel.tasks.slice().sort((a,b)=>Number(!root.dataModel.recommendations.includes(a.id))-Number(!root.dataModel.recommendations.includes(b.id))||a.layer-b.layer)
                        ScrollBar.vertical: ScrollBar {}
                        delegate: ItemDelegate { required property var modelData; width:ListView.view.width; highlighted:root.selectedTask===modelData.id; onClicked:root.selectedTask=modelData.id
                            contentItem: Column { spacing:3; Label { width:parent.width; text:modelData.title; textFormat:Text.PlainText; elide:Text.ElideRight; color:theme.ink } Label { text:modelData.blocked.length?root.tr("Ожидает предпосылок","Blocked"):modelData.state==="done"?root.tr("Отмечена завершённой","Marked done"):root.tr("Доступна","Available"); color:theme.ink2; font.pixelSize:11 } }
                        }
                    }
                }
                ColumnLayout {
                    Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumWidth:0
                    Label { Layout.fillWidth:true; text:root.mission?root.mission.title:root.tr("Создайте миссию в OPUS","Create a mission in OPUS"); textFormat:Text.PlainText; wrapMode:Text.Wrap; color:theme.ink; font.pixelSize:20; font.bold:true }
                    ScrollView { Layout.fillWidth:true; Layout.fillHeight:true; clip:true; TextArea { text:root.mission?root.mission.brief:""; readOnly:true; wrapMode:TextEdit.Wrap; textFormat:TextEdit.PlainText } }
                    Label { text:root.tr("Команда · существующий профиль Harness","Team · existing Harness profile"); color:theme.ink2 }
                    RowLayout { Layout.fillWidth:true
                    ComboBox { id:profiles; Layout.fillWidth:true; textRole:"name"; valueRole:"id"; model:[{id:"",name:root.tr("Без профиля","No profile")}].concat(bridge.agentProfiles); enabled:!bridge.running; currentIndex: Math.max(0,model.findIndex(p=>p.id===bridge.activeAgentProfileId)); onActivated:bridge.setActiveAgentProfile(currentValue) }
                    Button { text:root.tr("Профили…","Profiles…"); enabled:!bridge.running; onClicked:{root.close();host.openOrchestraProfiles()} }
                    }
                    CheckBox { text:root.tr("Разрешить штатное делегирование субагентам","Enable existing subagent delegation"); checked:bridge.useSubagents; enabled:!bridge.running&&bridge.mode==="agent"; onClicked:bridge.setUseSubagents(checked) }
                    Label { Layout.fillWidth:true; wrapMode:Text.Wrap; color:theme.ink2; text:root.tr("Только Agent. Модель и разрешения сохраняются. Зависимости не запускаются автоматически.","Agent only. Current model and permissions apply. Prerequisites never auto-run.") }
                    RowLayout { Layout.fillWidth:true
                        Button { text:root.tr("Режим Agent","Agent mode"); enabled:!bridge.running&&bridge.mode!=="agent"; onClicked:bridge.setMode("agent") }
                        Item { Layout.fillWidth:true }
                        Button { text:root.tr("Запустить…","Run…"); enabled:root.loaded&&!!root.mission&&!root.mission.blocked.length&&root.mission.state!=="done"&&!bridge.running&&bridge.mode==="agent"&&bridge.connected; onClicked:confirmLaunch.open() }
                    }
                }
            }
            RowLayout {
                spacing:12
                ListView { Layout.preferredWidth:Math.min(300,root.width*0.35); Layout.fillHeight:true; clip:true; spacing:4; model:root.dataModel.runs
                    ScrollBar.vertical:ScrollBar {}
                    delegate: ItemDelegate { required property var modelData; width:ListView.view.width; highlighted:root.selectedRun===modelData.id; onClicked:root.selectedRun=modelData.id
                        contentItem:Column { spacing:3; Label { width:parent.width; text:modelData.title; textFormat:Text.PlainText; elide:Text.ElideRight; color:theme.ink } Label { text:root.stateLabel(modelData.displayState); color:theme.ink2; font.pixelSize:11 } }
                    }
                }
                ColumnLayout {
                    Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumWidth:0
                    Label { Layout.fillWidth:true; text:root.receipt?root.receipt.title:root.tr("Нет запусков","No runs"); textFormat:Text.PlainText; wrapMode:Text.Wrap; font.pixelSize:20; color:theme.ink }
                    Label { Layout.fillWidth:true; wrapMode:Text.Wrap; color:theme.ink2; text:root.receipt?root.stateLabel(root.receipt.displayState)+" · "+root.receipt.created+" · "+root.receipt.profile:""; textFormat:Text.PlainText }
                    Label { Layout.fillWidth:true; color:theme.ink; wrapMode:Text.Wrap; text:root.trace.counts?root.tr("Этапы / инструменты / ошибки: ","Steps / tools / errors: ")+root.trace.counts.step+" / "+root.trace.counts.tool+" / "+root.trace.counts.error:"" }
                    Label { Layout.fillWidth:true; wrapMode:Text.Wrap; color:theme.ink; textFormat:Text.PlainText; text:root.trace.report?root.tr("Проверка Harness: ","Harness verification: ")+root.trace.report.verification+" · "+root.tr("Принятие Harness: ","Harness accepted: ")+String(root.trace.report.accepted)+" · "+root.tr("Проверок: ","Checks: ")+root.trace.report.checkCount+" · "+JSON.stringify(root.trace.report.checks):root.tr("Нет отчёта Harness","No Harness report") }
                    Label { Layout.fillWidth:true; color:theme.ink2; text:root.tr("Связи: Harness → подтверждённые события агентов","Links: Harness → observed agent events") }
                    ListView { Layout.fillWidth:true; Layout.preferredHeight:100; clip:true; model:root.trace.agents||[]; ScrollBar.vertical:ScrollBar {}
                        delegate:Label { required property var modelData; width:ListView.view.width; text:"↳ "+modelData.name+"   "+root.tr("старт / финиш / ошибки / неизвестно: ","start / finish / errors / unknown: ")+modelData.started+" / "+modelData.finished+" / "+modelData.failed+" / "+modelData.unknown; color:theme.ink; textFormat:Text.PlainText; elide:Text.ElideRight; padding:4 }
                    }
                    ListView { Layout.fillWidth:true; Layout.fillHeight:true; clip:true; model:(root.trace.events||[]).slice().reverse(); ScrollBar.vertical:ScrollBar {}
                        delegate:Label { required property var modelData; width:ListView.view.width; text:modelData.kind+" · "+modelData.event; color:theme.ink2; textFormat:Text.PlainText; elide:Text.ElideRight; padding:4 }
                    }
                    Button { text:root.tr("Открыть связанный диалог","Open linked conversation"); enabled:!!root.receipt&&!!root.receipt.session&&!bridge.running; onClicked:{const r=host.openCognitioChat(root.receipt.session);if(r.ok)root.close();else root.feedback=r.error} }
                    Label { Layout.fillWidth:true; wrapMode:Text.Wrap; color:theme.ink2; text:root.receipt?root.tr("Приёмка человеком: ","Human review: ")+root.receipt.review+" · "+root.tr("Статус миссии OPUS не меняется","OPUS mission status unchanged"):"" }
                    RowLayout { Layout.fillWidth:true
                        Button { text:root.tr("Принять вручную","Accept manually"); enabled:!!root.receipt&&["ended","runtime_error"].includes(root.receipt.state); onClicked:root.result(bridge.orchestraReview(root.selectedRun,"accepted")) }
                        Button { text:root.tr("На доработку","Request changes"); enabled:!!root.receipt&&["ended","runtime_error"].includes(root.receipt.state); onClicked:root.result(bridge.orchestraReview(root.selectedRun,"changes_requested")) }
                        Button { text:root.tr("Удалить запись…","Remove record…"); enabled:!!root.receipt&&root.receipt.displayState!=="running"; onClicked:{removeDialog.kind="runs";removeDialog.ident=root.selectedRun;removeDialog.open()} }
                    }
                }
            }
            RowLayout {
                spacing:12
                ColumnLayout { Layout.preferredWidth:Math.min(300,root.width*0.35); Layout.fillHeight:true
                    TextField { id:pathField; Layout.fillWidth:true; placeholderText:root.tr("Путь файла в проекте","Project-relative file path") }
                    Button { text:root.tr("Текущий открытый файл","Current open file"); Layout.fillWidth:true; enabled:!!bridge.openPath; onClicked:pathField.text=bridge.openPath }
                    Button { text:root.tr("Сохранить текстовую версию","Capture text baseline"); Layout.fillWidth:true; enabled:!bridge.running&&!!pathField.text.trim(); onClicked:{const r=bridge.orchestraCapture(pathField.text.trim());root.result(r);if(r.ok){root.selectedBase=r.id;root.difference=({})}} }
                    ListView { Layout.fillWidth:true; Layout.fillHeight:true; clip:true; model:root.dataModel.baselines; ScrollBar.vertical:ScrollBar {}
                        delegate: ItemDelegate {
                            required property var modelData
                            width: ListView.view.width
                            highlighted: root.selectedBase === modelData.id
                            onClicked: {
                                root.selectedBase = modelData.id
                                root.difference = ({})
                            }
                            contentItem: Column {
                                Label { width: parent.width; text: modelData.path; textFormat: Text.PlainText; elide: Text.ElideRight; color: theme.ink }
                                Label { text: modelData.created; color: theme.ink2; font.pixelSize: 10 }
                            }
                        }
                    }
                }
                ColumnLayout { Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumWidth:0
                    Label { Layout.fillWidth:true; wrapMode:Text.Wrap; textFormat:Text.PlainText; color:theme.ink; text:root.base?root.base.path:root.tr("Выберите сохранённую версию","Select a baseline"); font.pixelSize:18 }
                    Label { Layout.fillWidth:true; wrapMode:Text.Wrap; color:theme.ink2; text:root.tr("UTF-8 · 64 КиБ · локальное хранение без шифрования. Сравнение с диском; файлы не изменяются.","UTF-8 · 64 KiB · local unencrypted storage. Compare to disk; no file changes.") }
                    RowLayout { Layout.fillWidth:true; Button { text:root.tr("Сравнить","Compare"); enabled:!!root.base; onClicked:{root.difference=bridge.orchestraDiff(root.selectedBase);if(!root.difference.ok)root.feedback=root.difference.error} } Button { text:root.tr("Удалить снимок…","Remove baseline…"); enabled:!!root.base; onClicked:{removeDialog.kind="baselines";removeDialog.ident=root.selectedBase;removeDialog.open()} } }
                    Label { Layout.fillWidth:true; color:theme.ink2; text:root.difference.ok?(root.difference.same?root.tr("Байты совпадают","Bytes identical"):root.tr("Файл изменён","File changed"))+(root.difference.truncated?root.tr(" · вывод сокращён"," · output truncated"):""):"" }
                    ScrollView { Layout.fillWidth:true; Layout.fillHeight:true; clip:true; TextArea { readOnly:true; textFormat:TextEdit.RichText; wrapMode:TextEdit.Wrap; font.family:"monospace"; text:root.difference.ok?"<pre>"+root.diffMarkup(root.difference.diff)+"</pre>":"" } }
                }
            }
            ColumnLayout {
                Layout.fillWidth:true;Layout.fillHeight:true
                Label { Layout.fillWidth:true;wrapMode:Text.Wrap;color:theme.ink2;text:root.tr("Плановые зависимости OPUS, не фактический граф исполнения. Выберите узел; прокрутите для просмотра всего плана.","OPUS planned dependencies, not runtime edges. Select a node; scroll to inspect the full plan.") }
                OrchestraGraph { Layout.fillWidth:true;Layout.fillHeight:true;tasks:root.dataModel.tasks;selected:root.selectedTask;en:host.lang==="en";onChosen:ident=>root.selectedTask=ident }
                RowLayout { Layout.fillWidth:true;Label { Layout.fillWidth:true;text:root.mission?root.mission.title:"";textFormat:Text.PlainText;elide:Text.ElideRight;color:theme.ink } Button { text:root.tr("Открыть миссию","Open mission");enabled:!!root.mission;onClicked:root.section=0 } }
            }
        }
        Label { Layout.fillWidth:true; wrapMode:Text.Wrap; textFormat:Text.PlainText; color:theme.ink2; text:root.feedback || root.tr("Ctrl+Shift+R · Без автоматического запуска и изменения статуса OPUS","Ctrl+Shift+R · No auto-run or OPUS status changes") }
    }
    Dialog {
        id: confirmLaunch
        title: root.tr("Запустить выбранную миссию?", "Run selected mission?")
        modal: true
        standardButtons: Dialog.Ok | Dialog.Cancel
        anchors.centerIn: parent
        width: 360 + leftPadding + rightPadding
        contentItem: Label {
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.tr("Harness получит сохранённую инструкцию OPUS и сможет использовать инструменты согласно текущим разрешениям.",
                          "Harness receives the saved OPUS instruction and may use tools under current permissions.")
                + "\n\n" + root.tr("Модель: ", "Model: ") + bridge.modelName
                + "\n" + root.tr("Разрешения: ", "Approval: ") + bridge.approvalMode
        }
        onAccepted: {
            const r = host.launchOrchestra(root.selectedTask, root.dataModel.revision)
            if (!r.ok) {
                root.feedback = r.error
                root.reload()
            }
        }
    }
    Dialog { id:removeDialog; property string kind:""; property string ident:""; title:root.tr("Удалить локальную запись?","Remove local record?"); modal:true; standardButtons:Dialog.Ok|Dialog.Cancel; anchors.centerIn:parent; onAccepted:root.result(bridge.orchestraRemove(kind,ident)) }
}
