import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Sapientia.js" as Sapientia

Item {
    id: root
    property var host
    property var timelineModel: ({rows:[],total:0,invalid:0,partial:true})
    property bool history: false
    property var selected: null
    property bool inspectorExpanded: true
    property string notice: ""
    property string historyFilter: "all"
    readonly property var result: bridge.sapientiaResult
    readonly property bool en: host.lang === "en"
    readonly property var historyRows: (timelineModel.rows||[]).filter(r=>historyFilter==="all"||r.kind===historyFilter)
    function tr(ru,english) {return en?english:ru}
    function reset() { selected=null; notice=""; history=false; historyFilter="all"; query.clear(); pathFilter.clear(); bridge.cancelSapientia() }
    function search() { if(bridge.sapientiaBusy)return; selected=null; notice=""; bridge.searchSapientia(query.text.trim(),pathFilter.text.trim()) }
    function labelFor(kind) {
        switch(kind) {
        case "mission":return tr("Миссия создана","Mission created")
        case "decision":return tr("Решение записано","Decision recorded")
        case "artifact":return tr("Артефакт зарегистрирован","Artifact registered")
        case "session":return tr("Сессия сохранена","Session saved")
        case "run_record":return tr("Запись запуска создана","Run record created")
        case "run_end":return tr("Исход запуска записан","Run outcome recorded")
        case "review":return tr("Решение о приёмке","Review recorded")
        case "baseline":return tr("Версия сохранена","Baseline saved")
        default:return kind
        }
    }
    function detailFor(r) {
        const labels={ended:tr("Исполнение окончено","Execution ended"),runtime_error:tr("Ошибка исполнения","Runtime error"),not_started:tr("Не запущено","Not started"),accepted:tr("Принято человеком","Human accepted"),changes_requested:tr("На доработку","Changes requested"),unreviewed:tr("Без приёмки","Unreviewed"),draft:tr("Черновик","Draft"),template:tr("Шаблон","Template"),bookmark:tr("Закладка","Bookmark")}
        return labels[r.detail]||r.detail||""
    }
    function go(r) {
        if(!r)return
        host.activateIntellectus({kind:r.target,id:r.id,title:r.title})
    }
    ThemeTokens { id: theme; themeName:bridge.appearanceTheme; light:bridge.isLightTheme; compact:bridge.density==="compact" }
    component Sub: Label { color:theme.ink2; font.pixelSize:Math.round(12*(root.host.textScale||1)); textFormat:Text.PlainText; wrapMode:Text.Wrap }
    component Head: Label { color:theme.ink; font.bold:true; font.pixelSize:Math.round(16*(root.host.textScale||1)); textFormat:Text.PlainText; wrapMode:Text.Wrap }
    ColumnLayout {
        anchors.fill:parent; spacing:8
        RowLayout {
            Layout.fillWidth:true
            Head { Layout.fillWidth:true; text:"SAPIENTIA" }
            Button { text:root.tr("Поиск","Discover"); checkable:true; checked:!root.history; onClicked:root.history=false }
            Button { text:root.tr("История","Timeline"); checkable:true; checked:root.history; onClicked:root.history=true }
        }
        StackLayout {
            Layout.fillWidth:true; Layout.fillHeight:true; currentIndex:root.history?1:0
            ColumnLayout {
                spacing:6
                Sub { Layout.fillWidth:true; text:root.tr("Локальный поиск по содержимому. Все слова должны встретиться в одной строке; приоритет точным совпадениям.","Local content search. All words must occur on one line; exact matches rank higher.") }
                RowLayout {
                    Layout.fillWidth:true
                    TextField { id:query; Layout.fillWidth:true; maximumLength:160; placeholderText:root.tr("Например: phase exposure","Example: phase exposure"); onAccepted:root.search() }
                    Button { text:bridge.sapientiaBusy?root.tr("Отмена","Cancel"):root.tr("Найти","Search"); enabled:bridge.sapientiaBusy||query.text.trim().length>=2; onClicked:{if(bridge.sapientiaBusy){root.selected=null;bridge.cancelSapientia()}else root.search()} }
                }
                TextField { id:pathFilter; Layout.fillWidth:true; maximumLength:160; placeholderText:root.tr("Необязательно: часть пути / расширение","Optional: path substring / extension"); onAccepted:root.search() }
                Sub { Layout.fillWidth:true; text:bridge.sapientiaBusy?root.tr("Чтение локальных файлов…","Reading local files…"):(root.result.error|| (root.result.query!==undefined ? root.tr("Прочитано ","Read ")+root.result.scanned+" / "+root.result.candidates+root.tr(" файлов · пропущено "," files · skipped ")+root.result.skipped+root.tr(" · совпадений "," · matches ")+root.result.totalMatches+root.tr(" · запрос: "," · query: ")+root.result.query:root.tr("До 400 текстовых файлов из видимого индекса за запрос; 12 МиБ, до 256 КиБ на файл.","Up to 400 text files from the visible index per query; 12 MiB, up to 256 KiB per file."))); maximumLineCount:3; elide:Text.ElideRight }
                Sub { Layout.fillWidth:true; visible:root.result.query!==undefined; text:root.tr("Покрытие ограничено индексом и лимитами; максимум 3 строки на файл и 60 результатов. ","Coverage is limited by the index and budgets; at most 3 lines per file and 60 results. ")+(root.result.limited?root.tr("Достигнут лимит сканирования.","Scan limit reached."):""); maximumLineCount:3; elide:Text.ElideRight }
                ListView {
                    Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:60; clip:true; spacing:4; model:root.result.rows||[]
                    ScrollBar.vertical:ScrollBar{}
                    Sub { anchors.centerIn:parent; width:parent.width-12; horizontalAlignment:Text.AlignHCenter; visible:root.result.query!==undefined&&(!root.result.rows||!root.result.rows.length); text:root.tr("Нет совпадений в просмотренных файлах.","No matches in scanned files.") }
                    delegate:ItemDelegate {
                        required property var modelData; width:ListView.view.width; highlighted:!!root.selected&&root.selected.path===modelData.path&&root.selected.line===modelData.line
                        onClicked:{root.selected=modelData;root.notice="";root.inspectorExpanded=true}
                        contentItem:Column {
                            spacing:3
                            Label { width:parent.width; text:modelData.path+":"+modelData.line; textFormat:Text.PlainText; color:theme.ink; font.bold:true; elide:Text.ElideMiddle }
                            Sub { width:parent.width; text:modelData.text; maximumLineCount:2; elide:Text.ElideRight }
                            Sub { width:parent.width; text:root.tr("Баллы ","Score ")+modelData.score+(modelData.phrase?root.tr(" · фраза"," · phrase"):"")+root.tr(" · точных слов "," · exact words ")+modelData.exact; elide:Text.ElideRight; maximumLineCount:1 }
                        }
                    }
                }
                RowLayout { Layout.fillWidth:true; visible:!!root.selected
                    Head { Layout.fillWidth:true; text:root.tr("Smart Inspector · снимок","Smart Inspector · snapshot") }
                    Button { text:root.inspectorExpanded?root.tr("Свернуть","Collapse"):root.tr("Развернуть","Expand"); onClicked:root.inspectorExpanded=!root.inspectorExpanded }
                }
                Sub { Layout.fillWidth:true; visible:!!root.selected; text:root.selected?root.selected.path+":"+root.selected.line+root.tr(" · строка на момент поиска"," · line at search time"):""; maximumLineCount:2; elide:Text.ElideMiddle }
                ScrollView { Layout.fillWidth:true; visible:!!root.selected&&root.inspectorExpanded; Layout.preferredHeight:visible?Math.min(76,root.height*.17):0; clip:true; TextArea { text:root.selected?root.selected.text:""; readOnly:true; selectByMouse:true; textFormat:TextEdit.PlainText; wrapMode:TextEdit.Wrap; font.family:theme.mono; font.pixelSize:12 } }
                RowLayout {
                    Layout.fillWidth:true; visible:!!root.selected
                    Button { Layout.fillWidth:true; text:root.tr("Открыть файл","Open file"); onClicked:if(root.selected)host.openSapientiaLine(root.selected.path,root.selected.line) }
                    Button { Layout.fillWidth:true; text:root.tr("В контекст","Stage"); enabled:!!root.selected&&!bridge.running; onClicked:if(root.selected)root.notice=bridge.attachProjectContext(root.selected.path)?root.tr("Файл подготовлен. Не отправлен.","File staged. Not sent."):bridge.statusText }
                    Button { Layout.fillWidth:true; text:root.tr("В черновик","Draft"); enabled:!!root.selected&&!bridge.running; onClicked:if(root.selected){const draft=Sapientia.inspectorDraft(root.selected,root.en);if(draft){const r=host.stageOpusDraft(draft);root.notice=r.ok?root.tr("Черновик подготовлен","Draft prepared"):r.error}} }
                    Button { text:"+"; Accessible.name:root.tr("Закрепить файл","Pin file"); onClicked:if(root.selected)root.notice=host.pinIntellectus("file",root.selected.path,root.selected.path.split('/').pop())?root.tr("Закреплено","Pinned"):root.tr("Не удалось закрепить","Pin failed") }
                }
                Sub { Layout.fillWidth:true; visible:!!root.notice; text:root.notice; maximumLineCount:2; elide:Text.ElideRight }
            }
            ColumnLayout {
                spacing:7
                Head { Layout.fillWidth:true; text:root.tr("Интеллектуальная хронология","Intellectual timeline") }
                Sub { Layout.fillWidth:true; text:root.tr("Датированные сохранённые записи, не полный журнал действий. Время UTC.","Dated surviving records, not a complete audit log. UTC time.") }
                ComboBox { Layout.fillWidth:true; textRole:"label"; valueRole:"id"; model:[{id:"all",label:root.tr("Все события","All records")},...['mission','decision','artifact','session','run_record','run_end','review','baseline'].map(k=>({id:k,label:root.labelFor(k)}))]; onActivated:root.historyFilter=currentValue; currentIndex:Math.max(0,model.findIndex(x=>x.id===root.historyFilter)) }
                Sub { Layout.fillWidth:true; text:root.historyRows.length+root.tr(" / "," / ")+root.timelineModel.total+root.tr(" записей · до 100 последних"," records · latest 100")+(root.timelineModel.partial?root.tr(" · часть источников недоступна"," · some sources unavailable"):"")+(root.timelineModel.invalid?root.tr(" · некорректных дат: "," · invalid dates: ")+root.timelineModel.invalid:""); maximumLineCount:2; elide:Text.ElideRight }
                ListView { Layout.fillWidth:true; Layout.fillHeight:true; clip:true; spacing:4; model:root.historyRows; ScrollBar.vertical:ScrollBar{}
                    delegate:ItemDelegate { required property var modelData; width:ListView.view.width; onClicked:root.go(modelData)
                        contentItem:Column { spacing:3
                            Sub { width:parent.width; text:modelData.time.replace('T',' ').replace('+00:00',' UTC')+" · "+root.labelFor(modelData.kind); maximumLineCount:2; elide:Text.ElideRight }
                            Label { width:parent.width; text:modelData.title; color:theme.ink; font.bold:true; textFormat:Text.PlainText; elide:Text.ElideMiddle }
                            Sub { width:parent.width; visible:!!text; text:root.detailFor(modelData); maximumLineCount:1; elide:Text.ElideRight }
                        }
                    }
                }
            }
        }
    }
}
