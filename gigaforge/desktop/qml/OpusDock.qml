import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: root
    property var host
    property var board: ({revision:0,tasks:[],decisions:[],artifacts:[]})
    property bool loaded: false
    property string selectedId: ""
    property string feedback: ""
    property var deps: []
    property string editingState: "todo"
    property int section: 0
    property bool dirty: false
    property bool filling: false
    readonly property bool pending: dirty || !!decisionTitle.text.trim() || !!decisionReason.text.trim() || !!artifactPath.text.trim()
    property var comparison: ({})
    readonly property bool en: host.lang === "en"
    readonly property var task: board.tasks.find(function(t){return t.id===selectedId}) || null
    readonly property var decisions: board.decisions.filter(function(r){return r.task===selectedId})
    readonly property var artifacts: board.artifacts.filter(function(r){return r.task===selectedId})
    readonly property var filtered: board.tasks.filter(function(t){
        let match = !filter.text.trim() || (t.title+" "+t.brief).toLowerCase().includes(filter.text.trim().toLowerCase())
        return match && (scope.currentValue==="all" || (scope.currentValue==="blocked" ? t.blocked.length>0 : t.state===scope.currentValue && !t.blocked.length))
    })
    function tr(ru, eng) { return en ? eng : ru }
    function stateName(t) { return t.blocked.length ? tr("Ожидает зависимостей","Blocked") : t.state==="done" ? tr("Завершено вручную","Marked done") : t.state==="doing" ? tr("В работе · план","In progress · plan") : tr("Готово к началу","Ready") }
    function stateColor(t) { return t.blocked.length ? theme.ink2 : t.state==="done" ? (theme.light ? "#17634F" : "#79DEC5") : t.state==="doing" ? theme.primaryDeep : theme.ink }
    function reload() {
        const r=bridge.opusList()
        loaded=r.ok; feedback=r.ok ? "" : r.error
        board=r.ok ? r.board : ({revision:0,tasks:[],decisions:[],artifacts:[]})
    }
    function fill(id) {
        filling=true; selectedId=id; comparison=({}); section=0
        titleField.text=task ? task.title : ""; briefField.text=task ? task.brief : ""; deps=task ? task.deps.slice() : []
        editingState=task ? task.state : "todo"
        stateBox.currentIndex=["todo","doing","done"].indexOf(editingState)
        decisionTitle.clear(); decisionReason.clear(); artifactPath.clear()
        dirty=false; filling=false
    }
    function show(taskId) { reload(); filter.clear(); scope.currentIndex=0; fill(taskId && board.tasks.some(t=>t.id===taskId)?taskId:(taskId?"":(board.tasks.length ? board.tasks[0].id : ""))); if(taskId&&!task)feedback=tr("Миссия недоступна","Mission unavailable"); open() }
    function choose(id) { if (pending) { feedback=tr("Сохраните изменения или отмените редактирование.","Save or discard the current edits first."); return } fill(id); feedback="" }
    function apply(action,payload) {
        if(!loaded) return null
        const r=bridge.opusApply(board.revision,action,payload)
        if(!r.ok) { feedback=r.error; return null }
        board=r.board; feedback=tr("Сохранено локально","Saved locally"); return r
    }
    function saveTask() {
        const r=apply("saveTask",{id:selectedId,title:titleField.text,brief:briefField.text,state:editingState,deps:deps})
        if(r) fill(r.id)
    }
    function prepare() {
        if(dirty || !task || bridge.running) return
        const r=bridge.opusPrepare(selectedId)
        if(!r.ok){feedback=r.error;return}
        const staged=host.stageOpusDraft(r.draft)
        if(!staged.ok){feedback=staged.error;return}
        close()
    }
    function checkArtifact(id) {
        const r=bridge.opusCompare(id)
        if(!r.ok){feedback=r.error;return}
        comparison=Object.assign({},comparison,{[id]:r})
    }
    function requestClose() { if(pending) discardDialog.open(); else close() }
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(1040,parent.width-36)
    height: Math.min(720,parent.height-36)
    padding: 18
    modal: true
    focus: true
    closePolicy: Popup.NoAutoClose
    onOpened: filter.forceActiveFocus()
    onClosed: if(workflowDialog.visible) workflowDialog.close()
    Overlay.modal: Rectangle { color: "#B0000812" }
    ThemeTokens { id: theme; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact" }
    palette.window: theme.plate
    palette.base: theme.surface2
    palette.text: theme.ink
    palette.windowText: theme.ink
    palette.button: theme.surface2
    palette.buttonText: theme.ink
    palette.highlight: theme.primaryDeep
    palette.highlightedText: theme.ink
    font.family: theme.text
    font.pixelSize: 13
    background: Rectangle { radius: theme.radius; color: theme.rail; border.color: theme.lineStrong }
    contentItem: ColumnLayout {
        Keys.onEscapePressed: root.requestClose()
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true; spacing: 3
                Label { text: "O P U S"; color: theme.primaryDeep; font.bold: true; font.pixelSize: 14 }
                Label { text: root.tr("Мастерская проекта · задачи, решения, результаты","Project atelier · missions, decisions, artifacts"); color: theme.ink2; Layout.fillWidth: true; wrapMode: Text.Wrap }
            }
            Button { text: root.tr("Обновить","Reload"); enabled: !root.pending; onClicked: {const id=root.selectedId;root.reload();root.fill(root.board.tasks.some(t=>t.id===id)?id:"")} }
            Button { text: root.tr("Закрыть","Close"); onClicked: root.requestClose() }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 6
            Repeater {
                model: [ {name:root.tr("Готово","Ready"),count:root.board.tasks.filter(t=>t.state==="todo"&&!t.blocked.length).length}, {name:root.tr("В работе","In progress"),count:root.board.tasks.filter(t=>t.state==="doing").length}, {name:root.tr("Ожидает","Blocked"),count:root.board.tasks.filter(t=>t.blocked.length).length}, {name:root.tr("Завершено","Marked done"),count:root.board.tasks.filter(t=>t.state==="done").length} ]
                delegate: Rectangle {
                    required property var modelData
                    Layout.fillWidth: true; Layout.preferredHeight: 55; radius: theme.radiusControl; color: theme.surface2; border.color: theme.lineStrong
                    Column { anchors.centerIn: parent; spacing: 2; Label { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.count; font.pixelSize: 21; font.bold: true; color: theme.ink } Label { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.name; font.pixelSize: 11; color: theme.ink2 } }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 12
            ColumnLayout {
                Layout.preferredWidth: Math.min(300,root.width*0.36); Layout.minimumWidth: 165; Layout.fillHeight: true; spacing: 6
                TextField { id: filter; Layout.fillWidth: true; placeholderText: root.tr("Поиск задачи…","Find a mission…") }
                ComboBox { id: scope; Layout.fillWidth: true; textRole: "label"; valueRole: "value"; model: [{label:root.tr("Все задачи","All missions"),value:"all"},{label:root.tr("Готово","Ready"),value:"todo"},{label:root.tr("В работе","In progress"),value:"doing"},{label:root.tr("Ожидает","Blocked"),value:"blocked"},{label:root.tr("Завершено","Marked done"),value:"done"}] }
                Button { text: "+ " + root.tr("Новая задача","New mission"); Layout.fillWidth: true; enabled: root.loaded && !root.pending; onClicked: root.choose("") }
                Button { text: root.tr("Шаблоны процессов…","Workflow templates…"); Layout.fillWidth: true; enabled: root.loaded && !root.pending && !bridge.running; onClicked: workflowDialog.open() }
                ListView {
                    id: taskList; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 4; model: root.filtered
                    ScrollBar.vertical: ScrollBar {}
                    delegate: ItemDelegate {
                        required property var modelData
                        width: ListView.view.width; height: 58; highlighted: modelData.id===root.selectedId
                        onClicked: root.choose(modelData.id)
                        contentItem: Column { spacing: 5; Label { width: parent.width; text: modelData.title; textFormat: Text.PlainText; elide: Text.ElideRight; color: theme.ink; font.bold: true } Label { width: parent.width; text: root.stateName(modelData); color: root.stateColor(modelData); elide: Text.ElideRight; font.pixelSize: 11 } }
                    }
                }
                Label { text: root.board.tasks.length+" / 100"; color: theme.ink2 }
            }
            ColumnLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumWidth: 0; spacing: 7
                RowLayout {
                    Layout.fillWidth: true
                    Repeater {
                        model: [root.tr("Задача","Mission"),root.tr("Решения","Decisions"),root.tr("Результаты","Artifacts"),root.tr("Связи","Links")]
                        delegate: Button { required property int index; required property string modelData; Layout.fillWidth: true; text: modelData; checkable: true; checked: root.section===index; enabled: (index===root.section || !root.pending) && (index===0 || !!root.task); onClicked: root.section=index }
                    }
                }
                StackLayout {
                    Layout.fillWidth: true; Layout.fillHeight: true; currentIndex: root.section
                    ColumnLayout {
                        TextField { id: titleField; Layout.fillWidth: true; placeholderText: root.tr("Название задачи","Mission title"); maximumLength:160; onTextEdited: if(!root.filling)root.dirty=true }
                        ComboBox { id: stateBox; Layout.fillWidth: true; textRole: "label"; valueRole: "value"; model: [{label:root.tr("К выполнению","To do"),value:"todo"},{label:root.tr("В работе (вручную)","In progress (manual)"),value:"doing"},{label:root.tr("Завершено (вручную)","Done (manual)"),value:"done"}]; onActivated: {root.editingState=currentValue;root.dirty=true} }
                        ScrollView {
                            Layout.fillWidth: true; Layout.preferredHeight: 112; clip: true
                            TextArea { id: briefField; placeholderText: root.tr("Цель, ограничения, критерии приёмки…","Objective, constraints, acceptance criteria…"); wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; onTextChanged: if(!root.filling)root.dirty=true }
                        }
                        Label { Layout.fillWidth:true; text: root.tr("Предпосылки · выберите задачи, которые должны завершиться раньше","Prerequisites · select missions that must finish first"); wrapMode:Text.Wrap; color:theme.ink2 }
                        ListView {
                            Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 1
                            model: root.board.tasks.filter(t=>t.id!==root.selectedId)
                            ScrollBar.vertical: ScrollBar {}
                            delegate: CheckDelegate {
                                required property var modelData
                                width: ListView.view.width; height:36
                                text: modelData.title; checked: root.deps.indexOf(modelData.id)>=0
                                onClicked: {root.deps=checked?root.deps.concat([modelData.id]):root.deps.filter(id=>id!==modelData.id);root.dirty=true}
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Button { text: root.tr("Отменить правки","Discard edits"); enabled:root.dirty; onClicked:root.fill(root.selectedId) }
                            Item { Layout.fillWidth: true }
                            Button { text:root.tr("Сохранить","Save"); enabled:root.loaded&&titleField.text.trim().length>0&&(root.dirty||!root.task); onClicked:root.saveTask() }
                            Button { text:root.tr("В черновик","Stage draft"); enabled:!!root.task&&!root.dirty&&!bridge.running&&!root.task.blocked.length&&root.task.state!=="done"; onClicked:root.prepare() }
                        }
                        RowLayout { Layout.fillWidth:true
                            Button { text:root.tr("Удалить задачу…","Delete mission…"); enabled:!!root.task&&!root.dirty; onClicked:{deleteDialog.action="deleteTask";deleteDialog.itemId=root.selectedId;deleteDialog.open()} }
                            Item { Layout.fillWidth:true }
                            Button { text:root.tr("В шаблоны COGNITIO","Save to COGNITIO"); enabled:!!root.task&&!root.dirty; onClicked:{const r=bridge.opusSaveWorkflow(root.selectedId);root.feedback=r.ok?root.tr("Шаблон сохранён в COGNITIO · без зависимостей и статуса","Template saved in COGNITIO · no dependencies or status"):r.error} }
                        }
                    }
                    ColumnLayout {
                        Label { Layout.fillWidth: true; wrapMode:Text.Wrap; text: root.tr("Журнал решений сохраняет обоснования, а не только итог.","Keep the rationale, not just the outcome."); color: theme.ink2 }
                        ListView {
                            Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 4; model:root.decisions
                            ScrollBar.vertical: ScrollBar {}
                            delegate: Rectangle {
                                required property var modelData
                                width:ListView.view.width; height:decisionBody.implicitHeight+16; radius:theme.radiusControl; color:theme.surface2
                                ColumnLayout { id:decisionBody; anchors.left:parent.left; anchors.right:parent.right; anchors.top:parent.top; anchors.margins:8; spacing:4
                                    RowLayout { Layout.fillWidth:true; Label { Layout.fillWidth:true; text:modelData.title; wrapMode:Text.Wrap; textFormat:Text.PlainText; font.bold:true; color:theme.ink } ToolButton { text:"×"; onClicked:{deleteDialog.action="deleteDecision";deleteDialog.itemId=modelData.id;deleteDialog.open()} } }
                                    Label { Layout.fillWidth:true; text:modelData.reason; wrapMode:Text.Wrap; textFormat:Text.PlainText; color:theme.ink }
                                    Label { text:modelData.created; color:theme.ink2; font.pixelSize:10 }
                                }
                            }
                        }
                        TextField { id:decisionTitle; Layout.fillWidth:true; maximumLength:160; placeholderText:root.tr("Решение","Decision") }
                        ScrollView { Layout.fillWidth:true; Layout.preferredHeight:100; clip:true; TextArea { id:decisionReason; wrapMode:TextEdit.Wrap; placeholderText:root.tr("Почему выбрано это решение?","Why was this chosen?") } }
                        Button { text:root.tr("Очистить поля","Clear fields"); enabled:!!decisionTitle.text||!!decisionReason.text; onClicked:{decisionTitle.clear();decisionReason.clear()} }
                        Button { text:root.tr("Записать решение","Record decision"); enabled:!!root.task&&decisionTitle.text.trim()&&decisionReason.text.trim(); onClicked:{if(root.apply("addDecision",{task:root.selectedId,title:decisionTitle.text,reason:decisionReason.text})){decisionTitle.clear();decisionReason.clear()}} }
                    }
                    ColumnLayout {
                        Label { Layout.fillWidth:true; wrapMode:Text.Wrap; color:theme.ink2; text:root.tr("Ссылки на реальные файлы и контрольные SHA-256. Сравнение не заменяет проверку качества или резервное копирование.","Real file links and SHA-256 baselines. Equality is not quality verification or a backup.") }
                        ListView {
                            Layout.fillWidth:true; Layout.fillHeight:true; clip:true; spacing:6; model:root.artifacts
                            ScrollBar.vertical:ScrollBar {}
                            delegate:Rectangle {
                                required property var modelData
                                readonly property var result:root.comparison[modelData.id]||null
                                width:ListView.view.width; height:artifactBody.implicitHeight+16; radius:theme.radiusControl; color:theme.surface2
                                ColumnLayout { id:artifactBody; anchors.left:parent.left; anchors.right:parent.right; anchors.top:parent.top; anchors.margins:8; spacing:4
                                    Label { Layout.fillWidth:true; text:modelData.path; wrapMode:Text.WrapAnywhere; textFormat:Text.PlainText; color:theme.ink; font.bold:true }
                                    Label { Layout.fillWidth:true; text:modelData.size+" B · SHA-256 "+modelData.sha256.slice(0,16)+"…"; color:theme.ink2; elide:Text.ElideRight }
                                    Label { visible:!!result; Layout.fillWidth:true; wrapMode:Text.WrapAnywhere; textFormat:Text.PlainText; color:theme.ink; text:!result?"":result.state==="same"?root.tr("Байты совпадают","Bytes match"):result.state==="changed"?root.tr("Файл изменён · ","File changed · ")+result.current.slice(0,16)+"…":root.tr("Недоступен · ","Unavailable · ")+result.error }
                                    RowLayout { Layout.fillWidth:true; Button { text:root.tr("Сравнить","Compare"); onClicked:root.checkArtifact(modelData.id) } Button { text:root.tr("Открыть текст","Open text"); enabled:!root.pending; onClicked:{const r=bridge.opusCompare(modelData.id);if(!r.ok||r.state==="unavailable"){root.feedback=r.error;return}root.host.openProjectFile(modelData.path);if(bridge.openPath===modelData.path)root.close();else root.feedback=bridge.statusText} } Item { Layout.fillWidth:true } ToolButton { text:"×"; onClicked:{deleteDialog.action="deleteArtifact";deleteDialog.itemId=modelData.id;deleteDialog.open()} } }
                                }
                            }
                        }
                        TextField { id:artifactPath; Layout.fillWidth:true; placeholderText:root.tr("Относительный путь файла проекта","Project-relative file path"); maximumLength:1024 }
                        RowLayout { Layout.fillWidth:true; Button { text:root.tr("Очистить","Clear"); enabled:!!artifactPath.text; onClicked:artifactPath.clear() } Button { text:root.tr("Открытый файл","Current file"); enabled:!!bridge.openPath; onClicked:artifactPath.text=bridge.openPath } Button { text:root.tr("Зафиксировать","Capture baseline"); enabled:!!root.task&&artifactPath.text.trim()&&!bridge.running; onClicked:{if(root.apply("addArtifact",{task:root.selectedId,path:artifactPath.text}))artifactPath.clear()} } }
                    }
                    ColumnLayout {
                        spacing: 7
                        Label { Layout.fillWidth:true; wrapMode:Text.Wrap; color:theme.ink2; text:root.tr("Прямые зависимости и порядок выполнения. Выберите узел для перехода к задаче.","Direct dependencies and execution order. Select a node to open the mission.") }
                        Label { text:root.tr("Предпосылки","Prerequisites")+" · "+(root.task?root.task.deps.length:0); color:theme.ink; font.bold:true }
                        ListView {
                            Layout.fillWidth:true; Layout.fillHeight:true; clip:true; spacing:3
                            model:root.task?root.board.tasks.filter(t=>root.task.deps.indexOf(t.id)>=0):[]
                            ScrollBar.vertical: ScrollBar {}
                            delegate: ItemDelegate { required property var modelData; width:ListView.view.width; height:38; text:(modelData.state==="done"?"✓  ":"○  ")+modelData.title; onClicked:root.choose(modelData.id) }
                        }
                        Label { Layout.alignment:Qt.AlignHCenter; text:"↓"; color:theme.primaryDeep; font.pixelSize:20 }
                        Rectangle {
                            Layout.fillWidth:true; Layout.preferredHeight:72; radius:theme.radiusControl; color:theme.surface2; border.color:theme.primaryDeep
                            ColumnLayout { anchors.fill:parent; anchors.margins:9
                                Label { Layout.fillWidth:true; text:root.task?root.task.title:""; color:theme.ink; textFormat:Text.PlainText; elide:Text.ElideRight; font.bold:true }
                                Label { text:root.task?root.tr("Уровень ","Layer ")+root.task.layer+" · "+root.stateName(root.task):""; color:theme.ink2; Layout.fillWidth:true; elide:Text.ElideRight }
                            }
                        }
                        Label { Layout.alignment:Qt.AlignHCenter; text:"↓"; color:theme.primaryDeep; font.pixelSize:20 }
                        Label { text:root.tr("Зависящие задачи","Dependent missions")+" · "+(root.task?root.task.dependents.length:0); color:theme.ink; font.bold:true }
                        ListView {
                            Layout.fillWidth:true; Layout.fillHeight:true; clip:true; spacing:3
                            model:root.task?root.board.tasks.filter(t=>root.task.dependents.indexOf(t.id)>=0):[]
                            ScrollBar.vertical: ScrollBar {}
                            delegate: ItemDelegate { required property var modelData; width:ListView.view.width; height:38; text:(modelData.blocked.length?"○  ":"✓  ")+modelData.title; onClicked:root.choose(modelData.id) }
                        }
                    }
                }
            }
        }
        Label { Layout.fillWidth:true; wrapMode:Text.Wrap; textFormat:Text.PlainText; color:theme.ink2; text:root.feedback||root.tr("Статусы задаёт человек. Черновики не запускаются автоматически.","Statuses are user-managed. Staged drafts never run automatically.") }
    }
    Dialog {
        id: workflowDialog
        title: root.tr("Многоэтапный процесс","Multi-step workflow")
        anchors.centerIn: parent
        width: Math.min(root.width-24, 710)
        height: Math.min(root.height-24, 640)
        modal: true
        closePolicy: Popup.NoAutoClose
        property var templates: []
        property var preview: ({})
        property string notice: ""
        property bool editJson: false
        function validate() {
            preview=bridge.opusWorkflowPreview(workflowSource.text,workflowPrefix.text)
            notice=preview.ok?"":preview.error
        }
        function loadTemplate(index) {
            if(index>=0 && index<templates.length) { workflowSource.text=templates[index].source; validate() }
        }
        onOpened: {
            templates=bridge.opusWorkflowCatalog(root.en); workflowPrefix.clear(); notice=""; editJson=false
            workflowSelect.currentIndex=0; loadTemplate(0)
        }
        contentItem: ColumnLayout {
            spacing: 8
            Label { Layout.fillWidth:true; wrapMode:Text.Wrap; color:theme.ink2; text:root.tr("Создаёт новый план целиком, сохраняя зависимости. Не запускает Harness и не копирует статусы.","Creates a new plan atomically, retaining dependencies. Does not launch Harness or copy statuses.") }
            ComboBox { id:workflowSelect; Layout.fillWidth:true; model:workflowDialog.templates; textRole:"title"; onActivated: function(index) { workflowDialog.loadTemplate(index) } }
            RowLayout {
                Layout.fillWidth:true
                TextField { id:workflowPrefix; Layout.fillWidth:true; maximumLength:60; placeholderText:root.tr("Префикс задач (необязательно)","Mission prefix (optional)"); onTextChanged:workflowDialog.preview=({}) }
                Button { text:root.tr("Предпросмотр","Preview"); onClicked:workflowDialog.validate() }
            }
            RowLayout {
                Layout.fillWidth:true
                Button { Layout.fillWidth:true; text:root.tr("Экспорт плана в JSON","Export plan as JSON"); enabled:root.board.tasks.length>0; onClicked:{const r=bridge.opusWorkflowExport();if(r.ok){workflowPrefix.clear();workflowSource.text=r.source;workflowDialog.editJson=true;workflowDialog.validate()}else workflowDialog.notice=r.error} }
                Button { Layout.fillWidth:true; text:workflowDialog.editJson?root.tr("Скрыть JSON","Hide JSON"):root.tr("Изменить / вставить JSON","Edit / paste JSON"); onClicked:workflowDialog.editJson=!workflowDialog.editJson }
            }
            ScrollView { visible:workflowDialog.editJson; Layout.fillWidth:true; Layout.preferredHeight:visible?Math.min(135,workflowDialog.height*.24):0; clip:true; TextArea { id:workflowSource; font.family:theme.mono; font.pixelSize:11; textFormat:TextEdit.PlainText; wrapMode:TextEdit.Wrap; selectByMouse:true; onTextChanged:workflowDialog.preview=({}) } }
            Label { Layout.fillWidth:true; color:theme.ink2; wrapMode:Text.Wrap; text:workflowDialog.preview.ok?workflowDialog.preview.count+root.tr(" задач · "," missions · ")+workflowDialog.preview.edges+root.tr(" связей · "," edges · ")+workflowDialog.preview.levels+root.tr(" уровней · вместимость "," levels · capacity ")+(root.board.tasks.length+workflowDialog.preview.count)+" / 100":root.tr("Проверьте шаблон перед созданием.","Preview the template before creating it.") }
            ListView {
                Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:60; clip:true; spacing:4; model:workflowDialog.preview.steps||[]
                ScrollBar.vertical:ScrollBar{}
                delegate:Rectangle { required property var modelData; width:ListView.view.width; height:stepBody.implicitHeight+12; radius:theme.radiusControl; color:theme.surface2; border.color:theme.controlLine
                    ColumnLayout { id:stepBody; anchors.left:parent.left; anchors.right:parent.right; anchors.top:parent.top; anchors.margins:6; spacing:2
                        Label { Layout.fillWidth:true; color:theme.ink; font.bold:true; textFormat:Text.PlainText; text:"L"+modelData.layer+" · "+modelData.title; wrapMode:Text.Wrap }
                        Label { Layout.fillWidth:true; color:theme.ink2; textFormat:Text.PlainText; text:modelData.deps.length?root.tr("После: ","After: ")+modelData.deps.map(k=>{const d=workflowDialog.preview.steps.find(s=>s.key===k);return d?d.title:k}).join(" · "):root.tr("Готово к началу","Ready to start"); wrapMode:Text.Wrap }
                    }
                }
            }
            Label { Layout.fillWidth:true; visible:!!workflowDialog.notice; text:workflowDialog.notice; textFormat:Text.PlainText; color:theme.ink2; wrapMode:Text.Wrap }
            RowLayout {
                Layout.fillWidth:true
                Button { text:root.tr("Отмена","Cancel"); onClicked:workflowDialog.close() }
                Item { Layout.fillWidth:true }
                Button { text:root.tr("Создать план","Create plan"); enabled:workflowDialog.preview.ok===true&&root.board.tasks.length+workflowDialog.preview.count<=100&&!root.pending&&!bridge.running; onClicked:{const r=root.apply("instantiateWorkflow",{source:workflowSource.text,prefix:workflowPrefix.text});if(r){root.fill(r.id);root.feedback=root.tr("План создан · задачи не запущены","Plan created · no missions launched");workflowDialog.close()}else workflowDialog.notice=root.feedback} }
            }
        }
    }
    Dialog { id:discardDialog; title:root.tr("Отменить несохранённые правки?","Discard unsaved edits?"); anchors.centerIn:parent; modal:true; standardButtons:Dialog.Yes|Dialog.No; onAccepted:{root.dirty=false;root.close()} }
    Dialog { id:deleteDialog; property string action:""; property string itemId:""; title:root.tr("Удалить запись? Файлы останутся.","Delete record? Files remain."); anchors.centerIn:parent; modal:true; standardButtons:Dialog.Yes|Dialog.No; onAccepted:{if(root.apply(action,{id:itemId})&&action==="deleteTask")root.fill("")} }
}
