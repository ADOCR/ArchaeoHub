import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../themes"
import "../components"

// Localizar y explorar: sólo consulta. La edición sigue en las fichas y etiquetas existentes.
ColumnLayout {
    id: root
    objectName: "inventoryExplorer"
    spacing: 8
    signal labelRequested(var label)
    signal recordRequested(string record, var row)
    signal attachmentRequested(string attachment)
    signal labRequested(var values, string action)

    property var view: ({})
    property var current: ({action: "browse", values: {}})
    property var history: []
    property var record: null
    property var facets: ({operacion: [], pozo: [], nivel_std: []})
    property var thumbs: ({})
    property string notice: ""
    property bool failed: false
    property bool stale: true
    property bool gallery: false
    property int ticket: 0
    property int mediaTicket: 0
    property var waiting: ({})
    property var mediaWaiting: ({})
    property var thumbQueue: []
    property var photo: ({})
    property string photoError: ""
    property int photoIndex: 0
    readonly property bool wide: width >= 880
    readonly property var records: view.records || ({rows: [], total: 0, page: 0, pages: 1, collections: []})
    readonly property var boxes: view.containers || ({rows: [], total: 0, page: 0, pages: 1})
    readonly property var collectionIds: ["", "fragmentaria", "artefactos", "humanos", "fauna", "botanica", "carbon", "pendiente"]
    readonly property var collectionNames: [qsTr("Todas las colecciones"), qsTr("Fragmentaria"), qsTr("Artefactos"), qsTr("Restos óseos humanos"), qsTr("Fauna"), qsTr("Muestras botánicas"), qsTr("Carbón vegetal"), qsTr("Colección pendiente")]
    readonly property string databasePath: explorer.databasePath
    onDatabasePathChanged: reset()
    onVisibleChanged: if(visible){if(stale)refresh();focusScan()}

    function reset() {
        viewer.close();view={};record=null;history=[];thumbs={};thumbQueue=[];current={action:"browse",values:{}};notice="";failed=false;stale=true;scanField.text=""
        facets={operacion:[],pozo:[],nivel_std:[]}
        if(visible)Qt.callLater(refresh)
    }
    function focusScan() { scanField.forceActiveFocus();scanField.selectAll() }
    function known(value) { return value!==null&&value!==undefined&&String(value).trim().length>0 }
    function place(location) {
        if(!location||location.state==="none")return qsTr("Sin ubicación registrada")
        return location.state==="own"?location.text:qsTr("%1 (por %2)").arg(location.text).arg(location.from)
    }
    function pathText(path) { return (path||[]).map(p=>p.title).join(" › ") }
    function weightText(value) { return known(value)?qsTr("%1 g").arg(value):qsTr("Sin registrar") }
    function categoryText(items) { return (items||[]).map(c=>c.label+": "+c.value).join(" · ") }
    function snapshot() { return {action:current.action,values:current.values,record:record?record.id:"",scroll:grid.contentY-grid.originY} }

    // Toda consulta pasa por aquí: el lector, la búsqueda escrita y los botones.
    function run(action, values, options) {
        let parameters=Object.assign({},values)
        if(facets.operacion.length===0&&action!=="record")parameters.facets=true
        waiting=Object.assign({action:action,values:values},options||{})
        ticket=explorer.query(action,parameters)
        if(ticket>0){failed=false;notice=""}
    }
    function locate() {
        if(scanField.text.trim().length===0){focusScan();return}
        run("locate",{text:scanField.text},{push:true,scan:true})
        scanField.selectAll()
    }
    function openContainer(id) { run("browse",{container:id},{push:true}) }
    function goHome() { if(view.view!=="home")run("browse",{},{push:true}) }
    function goBack() {
        if(history.length===0)return
        let copy=history.slice();let entry=copy.pop()
        run(entry.action,entry.values,{back:copy,open:entry.record,scroll:entry.scroll})
    }
    function refresh() { run(current.action,current.values,{open:record?record.id:"",scroll:grid.contentY-grid.originY,keep:true}) }
    function openRecord(id) { run("record",{record:id},{detail:true}) }
    function closeRecord() { record=null;grid.forceActiveFocus() }
    function filter(key, value) {
        let values=Object.assign({},current.values);delete values.page;delete values.containerPage
        if(value)values[key]=value;else delete values[key]
        run(view.view==="container"?"browse":"search",values,{push:view.view==="home"})
    }
    function turn(step, select) { run(current.action,Object.assign({},current.values,{page:records.page+step}),{select:select||""}) }
    function turnBoxes(step) { run(current.action,Object.assign({},current.values,{containerPage:boxes.page+step}),{keep:true}) }
    function recordIndex() { return record?records.rows.findIndex(r=>r.id===record.id):-1 }
    function step(direction) {
        let index=recordIndex();if(index<0)return
        let next=index+direction
        if(next>=0&&next<records.rows.length){grid.currentIndex=next;openRecord(records.rows[next].id)}
        else if(records.page+direction>=0&&records.page+direction<records.pages)turn(direction,direction>0?"first":"last")
    }
    function canStep(direction) {
        let index=recordIndex();if(index<0)return false
        return (index+direction>=0&&index+direction<records.rows.length)||(records.page+direction>=0&&records.page+direction<records.pages)
    }
    function receive(action, result) {
        let options=waiting
        if(action==="record"){record=result.record;wantThumbs(covers(record).concat(record.photos.map(p=>p.id)),true);return}
        if(options.back!==undefined)history=options.back
        else if(options.push&&view.view){let copy=history.slice(-49);copy.push(snapshot());history=copy}
        let values=Object.assign({},options.values);delete values.text;delete values.facets
        // Tras leer un código se conserva la vista real, para poder paginar y regresar.
        if(action==="locate"){
            if(result.view==="container"){values={container:result.id};if(result.scope==="direct")values.scope="direct"}
            else{values={};if(result.query)values.query=result.query;if(result.loose)values.loose=true}
        }
        if(result.records)values.page=result.records.page
        current={action:result.view==="search"?"search":"browse",values:values}
        if(result.facets)facets=result.facets
        view=result;stale=false
        if(result.record)record=result.record
        else if(!options.keep)record=null
        if(options.push||options.back!==undefined)gallery=records.rows.length>0&&records.rows.every(r=>r.collection==="artefactos")&&records.rows.some(r=>r.photoCount>0)
        wantThumbs(records.rows.filter(r=>r.photo).map(r=>r.photo))
        if(record&&record.photos)wantThumbs(covers(record).concat(record.photos.map(p=>p.id)),true)
        let target=options.open||(options.select==="first"&&records.rows.length?records.rows[0].id:options.select==="last"&&records.rows.length?records.rows[records.rows.length-1].id:"")
        grid.currentIndex=records.rows.findIndex(r=>r.id===(result.record?result.record.id:target))
        Qt.callLater(function(){
            if(options.scroll!==undefined)grid.contentY=Math.max(grid.originY,Math.min(grid.originY+options.scroll,grid.originY+Math.max(0,grid.contentHeight-grid.height)))
            else if(result.record&&grid.currentIndex>=0)grid.positionViewAtIndex(grid.currentIndex,GridView.Center)
            else if(!options.keep)grid.positionViewAtBeginning()
        })
        if(target)Qt.callLater(()=>root.openRecord(target))
        if(options.scan)focusScan()
    }
    function covers(item) { return ((item.captureSets||{}).sets||[]).filter(s=>s.cover).map(s=>"capture:"+s.cover) }
    function captureText(counts) { return counts?[counts.photogrammetry?qsTr("3D"):"",counts.rti?qsTr("RTI"):""].filter(t=>t).join(" · "):"" }
    function wantThumbs(ids, first) {
        let missing=ids.filter(id=>thumbs[id]===undefined&&thumbQueue.indexOf(id)<0)
        thumbQueue=first?missing.concat(thumbQueue):thumbQueue.concat(missing)
        pump()
    }
    // Una sola solicitud de imágenes a la vez; la foto ampliada tiene prioridad.
    function pump() {
        if(mediaTicket>0||thumbQueue.length===0)return
        let part=thumbQueue.slice(0,12);thumbQueue=thumbQueue.slice(12)
        mediaWaiting={thumbnails:part};mediaTicket=explorer.media("thumbnails",{attachments:part})
    }
    function showPhoto(index) {
        if(!record||index<0||index>=record.photos.length)return
        photoIndex=index;photo={};photoError="";viewport.reset()
        if(!viewer.opened)viewer.open()
        let item=record.photos[index]
        if(item.missing){photoError=qsTr("El archivo de esta fotografía ya no está en el inventario. Recupera un respaldo.");return}
        if(mediaWaiting.thumbnails)thumbQueue=mediaWaiting.thumbnails.concat(thumbQueue)
        mediaWaiting={photo:item.id};mediaTicket=explorer.media("photo",{attachment:item.id})
    }

    Connections { target: explorer
        function onAnswered(answer, action, result, error) {
            if(answer===root.mediaTicket){
                root.mediaTicket=0;let wanted=root.mediaWaiting;root.mediaWaiting={}
                if(wanted.photo){
                    if(root.record&&root.record.photos[root.photoIndex]&&root.record.photos[root.photoIndex].id===wanted.photo){
                        let problem=error||(result.photo||{}).error||""
                        if(problem)root.photoError=problem;else root.photo=result.photo
                    }
                }else{
                    let copy=Object.keys(root.thumbs).length>1200?{}:Object.assign({},root.thumbs)
                    for(let id of wanted.thumbnails||[])copy[id]=error?{error:error}:result.thumbnails[id]
                    root.thumbs=copy
                }
                root.pump();return
            }
            if(answer!==root.ticket)return
            root.ticket=0
            if(error){root.failed=true;root.notice=error;if(root.waiting.scan)root.focusScan();return}
            root.receive(action,result.explorer)
        }
    }
    Connections { target: inventory
        // Tras corregir o ingresar en otra parte, la consulta se actualiza sin perder el lugar.
        function onCompleted(ok) {
            if(!ok||["add","import","forms.submit","forms.amend","forms.updateRecord","labels.location","lab.move","lab.split","lab.discard","lab.resolve","lab.situation","lab.recount","lab.reclassify","lab.revert","lab.link","lab.unlink","captures.save","captures.cover","captures.retire"].indexOf(inventory.operation)<0)return
            root.stale=true;root.facets={operacion:[],pozo:[],nivel_std:[]}
            if(root.visible)root.refresh()
        }
    }
    Shortcut { sequence: "Ctrl+L"; enabled: root.visible&&!viewer.opened; onActivated: root.focusScan() }
    Shortcut { sequence: "Alt+Left"; enabled: root.visible&&!viewer.opened; onActivated: root.goBack() }

    component Caption: Label { textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true }
    component Fact: ColumnLayout {
        property string name: ""
        property string value: ""
        visible: value.length>0; spacing: 1; Layout.fillWidth: true
        Caption { text: parent.name }
        Label { text: parent.value; textFormat: Text.PlainText; color: Theme.ink; wrapMode: Text.Wrap; Layout.fillWidth: true }
    }
    component Thumb: Rectangle {
        property string attachment: ""
        property bool many: false
        readonly property var state_: root.thumbs[attachment]
        color: Theme.surface2; radius: 8; clip: true
        Image { id: picture; anchors.fill: parent; anchors.margins: 1; asynchronous: true; cache: false; fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(320,320); source: parent.state_&&parent.state_.url?parent.state_.url:"" }
        Symbol { anchors.centerIn: parent; visible: picture.status!==Image.Ready&&parent.attachment.length===0; name: "image"; tint: Theme.muted }
        Symbol { anchors.centerIn: parent; visible: !!parent.state_&&!!parent.state_.error; name: "warning"; tint: Theme.warning }
    }

    RowLayout { Layout.fillWidth: true; spacing: 6
        IconButton { symbol: "back"; hint: qsTr("Volver al resultado anterior (Alt+Izquierda)"); enabled: root.history.length>0; opacity: enabled?1:.4; onClicked: root.goBack() }
        IconButton { symbol: "home"; hint: qsTr("Todas las cajas y envases"); onClicked: root.goHome() }
        AppField { id: scanField; objectName: "inventoryScanField"; Layout.fillWidth: true; maximumLength: 1000; placeholderText: qsTr("Lee un QR o escribe código, caja, pozo, artefacto…"); Accessible.name: qsTr("Leer código QR o buscar"); onAccepted: root.locate() }
        ActionButton { text: qsTr("Localizar"); variant: "primary"; onClicked: root.locate() }
        ActionButton { visible: explorer.busy; text: qsTr("Cancelar"); onClicked: explorer.cancel() }
        IconButton { symbol: "scan"; hint: qsTr("Preparar para leer con el lector (Ctrl+L)"); selected: scanField.activeFocus; onClicked: root.focusScan() }
    }
    Flow { Layout.fillWidth: true; spacing: 6
        component Choice: ComboBox {
            property string key: ""
            property var ids: []
            width: 168; currentIndex: Math.max(0,ids.indexOf(root.current.values[key]||"")); onActivated: root.filter(key,ids[currentIndex])
        }
        Choice { key: "collection"; ids: root.collectionIds; model: root.collectionNames; width: 190; Accessible.name: qsTr("Filtrar por colección") }
        Choice { key: "photos"; ids: ["","with","without"]; model: [qsTr("Con o sin fotos"),qsTr("Con fotografías"),qsTr("Sin fotografías")]; Accessible.name: qsTr("Filtrar por fotografías") }
        Choice { key: "captures"; ids: ["","photogrammetry","rti","without"]; model: [qsTr("Con o sin 3D/RTI"),qsTr("Con fotogrametría"),qsTr("Con RTI"),qsTr("Sin 3D ni RTI")]; Accessible.name: qsTr("Filtrar por fotogrametría o RTI") }
        Choice { key: "operacion"; ids: [""].concat(root.facets.operacion); model: [qsTr("Operación: todas")].concat(root.facets.operacion.map(v=>qsTr("Operación %1").arg(v))); Accessible.name: qsTr("Filtrar por operación") }
        Choice { key: "pozo"; ids: [""].concat(root.facets.pozo); model: [qsTr("Pozo: todos")].concat(root.facets.pozo.map(v=>qsTr("Pozo %1").arg(v))); Accessible.name: qsTr("Filtrar por pozo") }
        Choice { key: "nivel_std"; ids: [""].concat(root.facets.nivel_std); model: [qsTr("Nivel: todos")].concat(root.facets.nivel_std.map(v=>qsTr("Nivel %1").arg(v))); Accessible.name: qsTr("Filtrar por nivel") }
        ActionButton { visible: root.records.rows.length>0; text: root.gallery?qsTr("Ver como lista"):qsTr("Ver como galería"); onClicked: root.gallery=!root.gallery }
    }
    Label { visible: text.length>0; objectName: "inventoryExplorerNotice"; text: root.notice; textFormat: Text.PlainText; color: root.failed?Theme.error:Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
    ProgressBar { opacity: explorer.busy?1:0; indeterminate: true; Layout.fillWidth: true; Layout.preferredHeight: 3 }

    RowLayout { Layout.fillWidth: true; Layout.fillHeight: true; spacing: 14
        ColumnLayout { visible: root.wide||!root.record; Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 600; spacing: 6
            GridView { id: grid; objectName: "inventoryExplorerGrid"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                model: root.records.rows; activeFocusOnTab: true; keyNavigationEnabled: true; currentIndex: -1
                readonly property int columns: root.gallery?Math.max(1,Math.floor(width/190)):1
                cellWidth: Math.floor(width/columns); cellHeight: root.gallery?Math.round(150+74*Theme.scale):Math.round(88*Theme.scale)
                ScrollBar.vertical: ScrollBar {}
                Keys.onReturnPressed: if(currentIndex>=0)root.openRecord(root.records.rows[currentIndex].id)
                Keys.onEnterPressed: if(currentIndex>=0)root.openRecord(root.records.rows[currentIndex].id)
                header: ColumnLayout { width: grid.width; spacing: 8
                    Flow { visible: (root.view.path||[]).length>1; Layout.fillWidth: true; spacing: 2
                        Repeater { model: (root.view.path||[]).slice(0,-1); delegate: ActionButton { required property var modelData; variant: "quiet"; text: modelData.title+"  ›"; onClicked: root.openContainer(modelData.id) } }
                    }
                    RowLayout { visible: !!root.view.view; Layout.fillWidth: true; spacing: 10
                        ColumnLayout { Layout.fillWidth: true; spacing: 2
                            Label { objectName: "inventoryExplorerTitle"; textFormat: Text.PlainText; color: Theme.ink; font.pixelSize: Theme.h2; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true
                                text: root.view.view==="container"?root.view.title:root.view.view==="home"?qsTr("Cajas y envases"):root.view.loose?qsTr("Materiales sin envase"):root.view.query||root.current.values.query?qsTr("Resultados de «%1»").arg(root.current.values.query||root.view.query):qsTr("Materiales filtrados") }
                            Caption { visible: !!root.view.project; text: qsTr("%1 · Sitio %2").arg(root.view.project||"").arg(root.view.site||"") }
                            Label { visible: root.view.view==="container"; text: root.place(root.view.location); textFormat: Text.PlainText; color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        }
                        StatusBadge { visible: root.view.view==="container"; Layout.alignment: Qt.AlignTop; positive: !!root.view.location&&root.view.location.state!=="none"; text: !root.view.location||root.view.location.state==="none"?qsTr("Sin ubicación"):root.view.location.state==="own"?qsTr("Localizada"):qsTr("Ubicación heredada") }
                    }
                    Rectangle { visible: !!root.view.retired; Layout.fillWidth: true; implicitHeight: gone.implicitHeight+20; radius: 8; color: Theme.surface2; border.color: Theme.warning
                        ColumnLayout { id: gone; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10; spacing: 6
                            Label { objectName: "inventoryRetired"; text: root.view.retired?qsTr("Fuera de uso. Su contenido pasó a %1.").arg(root.view.retired.title):""; textFormat: Text.PlainText; color: Theme.ink; wrapMode: Text.Wrap; Layout.fillWidth: true }
                            ActionButton { text: root.view.retired?qsTr("Abrir %1").arg(root.view.retired.title):""; onClicked: root.openContainer(root.view.retired.id) }
                        }
                    }
                    Flow { visible: root.view.view==="container"; Layout.fillWidth: true; spacing: 8
                        Repeater { model: [{n:root.view.containerCount,t:qsTr("envases dentro")},{n:root.view.recordCount,t:qsTr("registros en total")},{n:root.view.directCount,t:qsTr("directos, sin otra bolsa")},{n:root.view.photoCount,t:qsTr("fotografías")}]
                            delegate: Rectangle { required property var modelData; width: 136; height: tile.implicitHeight+14; radius: 8; color: Theme.surface2
                                Column { id: tile; anchors.centerIn: parent; width: parent.width-10
                                    Label { text: parent.parent.modelData.n||0; width: parent.width; horizontalAlignment: Text.AlignHCenter; color: Theme.ink; font.pixelSize: Theme.h2; font.weight: Font.DemiBold }
                                    Label { text: parent.parent.modelData.t; width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: Theme.caption }
                                }
                            }
                        }
                    }
                    Caption { visible: (root.view.collectionCounts||[]).length>0; text: (root.view.collectionCounts||[]).map(c=>c.name+": "+c.count).join(" · ")+qsTr(" (registros, no piezas)") }
                    Flow { visible: root.view.view==="container"; Layout.fillWidth: true; spacing: 6
                        ActionButton { visible: !root.view.retired; text: qsTr("Trabajar en laboratorio…"); variant: "primary"; onClicked: root.labRequested({container:root.view.id},"move") }
                        ActionButton { text: qsTr("Etiqueta, QR y ubicación…"); onClicked: root.labelRequested({id:root.view.label,payload:root.view.payload}) }
                        ActionButton { visible: root.view.containerCount>0; text: root.view.scope==="direct"?qsTr("Incluir lo de sus bolsas"):qsTr("Sólo lo que está directo"); onClicked: root.filter("scope",root.view.scope==="direct"?"":"direct") }
                    }
                    Label { visible: root.boxes.rows.length>0&&root.view.view!=="home"; text: qsTr("Envases"); color: Theme.ink; font.weight: Font.DemiBold }
                    Repeater { model: root.boxes.rows
                        delegate: ItemDelegate { id: boxRow; required property var modelData; Layout.fillWidth: true; implicitHeight: boxText.implicitHeight+16; Accessible.name: modelData.title; onClicked: root.openContainer(modelData.id)
                            background: Rectangle { radius: 8; color: boxRow.hovered||boxRow.activeFocus?Theme.surface2:Theme.content; border.color: boxRow.activeFocus?Theme.accent:Theme.line }
                            contentItem: RowLayout { spacing: 10
                                Symbol { name: "box"; tint: Theme.muted }
                                ColumnLayout { id: boxText; Layout.fillWidth: true; spacing: 1
                                    Label { text: root.view.view==="search"?root.pathText(boxRow.modelData.path):boxRow.modelData.title; textFormat: Text.PlainText; color: Theme.ink; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Caption { text: (boxRow.modelData.records===0&&boxRow.modelData.containers===0?qsTr("Vacía"):qsTr("%1 registros · %2 envases dentro").arg(boxRow.modelData.records).arg(boxRow.modelData.containers))+" · "+root.place(boxRow.modelData.location); wrapMode: Text.NoWrap; elide: Text.ElideRight }
                                }
                                Symbol { name: "chevron"; tint: Theme.muted; rotation: -90 }
                            }
                        }
                    }
                    RowLayout { visible: root.boxes.pages>1; Layout.fillWidth: true
                        ActionButton { text: qsTr("Envases anteriores"); enabled: root.boxes.page>0; onClicked: root.turnBoxes(-1) }
                        Caption { text: qsTr("%1 envases · página %2 de %3").arg(root.boxes.total).arg(root.boxes.page+1).arg(root.boxes.pages) }
                        ActionButton { text: qsTr("Más envases"); enabled: root.boxes.page+1<root.boxes.pages; onClicked: root.turnBoxes(1) }
                    }
                    ActionButton { visible: root.view.view==="home"&&root.view.loose>0; text: qsTr("Materiales sin envase: %1").arg(root.view.loose||0); onClicked: root.run("search",{loose:true},{push:true}) }
                    Label { visible: root.records.total>0; text: qsTr("Materiales: %1 registros").arg(root.records.total); color: Theme.ink; font.weight: Font.DemiBold }
                    Label { visible: root.view.view==="home"&&root.boxes.total===0; text: qsTr("Todavía no hay envases. Aparecerán al ingresar materiales con caja o bolsa."); color: Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Label { visible: root.view.view!==undefined&&root.view.view!=="home"&&root.records.total===0; color: Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true
                        text: root.view.view==="search"?(root.boxes.total>0?qsTr("Ningún material coincide; arriba están los envases."):qsTr("Nada coincide. Prueba con menos palabras o quita filtros.")):root.view.recordCount===0&&root.view.containerCount===0?qsTr("Este envase está vacío en el inventario."):qsTr("No hay materiales con estos filtros.") }
                    Item { Layout.preferredHeight: 2 }
                }
                delegate: ItemDelegate { id: row; required property var modelData; required property int index
                    width: grid.cellWidth; height: grid.cellHeight; padding: 4; Accessible.name: modelData.title
                    readonly property bool chosen: !!root.record&&root.record.id===modelData.id
                    onClicked: {grid.currentIndex=index;root.openRecord(modelData.id)}
                    background: Item { Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 8; color: row.chosen?Theme.accentSoft:row.hovered?Theme.surface2:Theme.content; border.color: grid.activeFocus&&row.GridView.isCurrentItem?Theme.accent:Theme.line } }
                    contentItem: Item {
                        GridLayout { anchors.fill: parent; anchors.margins: 8; columns: root.gallery?1:2; columnSpacing: 10; rowSpacing: 5
                            Thumb { visible: root.gallery||row.modelData.collection!=="fragmentaria"||row.modelData.photoCount>0; attachment: row.modelData.photo; Layout.fillWidth: root.gallery; Layout.preferredWidth: root.gallery?-1:60; Layout.preferredHeight: root.gallery?136:56 }
                            ColumnLayout { Layout.fillWidth: true; Layout.fillHeight: true; spacing: 1
                                RowLayout { Layout.fillWidth: true
                                    Label { text: row.modelData.title; textFormat: Text.PlainText; color: Theme.ink; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Caption { visible: !root.gallery; Layout.fillWidth: false; text: [root.captureText(row.modelData.captures),row.modelData.photoCount>0?qsTr("%1 fotos").arg(row.modelData.photoCount):""].filter(t=>t).join(" · ") }
                                }
                                Caption { wrapMode: Text.NoWrap; elide: Text.ElideRight
                                    text: row.modelData.collection==="fragmentaria"?(row.modelData.categories.length?root.categoryText(row.modelData.categories):qsTr("Desglose sin registrar"))+" · "+qsTr("Peso: %1").arg(root.weightText(row.modelData.weight)):[row.modelData.collectionName,row.modelData.material,row.modelData.classification].filter(root.known).join(" · ") }
                                Caption { wrapMode: Text.NoWrap; elide: Text.ElideRight; text: [row.modelData.provenance,row.modelData.depth].filter(root.known).join(" · ")||qsTr("Procedencia sin registrar") }
                                Caption { visible: !root.gallery; wrapMode: Text.NoWrap; elide: Text.ElideRight; text: (root.pathText(row.modelData.path)||qsTr("Sin envase"))+(row.modelData.granularity==="group"&&row.modelData.collection!=="fragmentaria"?qsTr(" · Conjunto"):"") }
                            }
                        }
                    }
                }
            }
            RowLayout { visible: root.records.pages>1; Layout.fillWidth: true
                ActionButton { text: qsTr("Anterior"); enabled: root.records.page>0; onClicked: root.turn(-1) }
                Caption { text: qsTr("Página %1 de %2 · %3 registros").arg(root.records.page+1).arg(root.records.pages).arg(root.records.total) }
                ActionButton { text: qsTr("Siguiente"); enabled: root.records.page+1<root.records.pages; onClicked: root.turn(1) }
            }
        }
        Rectangle { visible: !!root.record||root.wide; Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 420; Layout.maximumWidth: root.wide?460:Number.POSITIVE_INFINITY; radius: Theme.radius; color: Theme.surface1; border.color: Theme.line
            EmptyState { visible: !root.record; anchors.centerIn: parent; width: parent.width-48; symbol: "scan"; title: qsTr("Elige un material"); description: qsTr("Su ficha, su procedencia, su ubicación y sus fotografías aparecerán aquí. Consultar no cambia ningún dato.") }
            ColumnLayout { visible: !!root.record; anchors.fill: parent; anchors.margins: 12; spacing: 8
                RowLayout { Layout.fillWidth: true; spacing: 4
                    ActionButton { text: root.wide?qsTr("Cerrar ficha"):qsTr("Volver al contenido"); symbol: "back"; onClicked: root.closeRecord() }
                    Item { Layout.fillWidth: true }
                    ActionButton { text: qsTr("Anterior"); enabled: root.canStep(-1); onClicked: root.step(-1) }
                    ActionButton { text: qsTr("Siguiente"); enabled: root.canStep(1); onClicked: root.step(1) }
                }
                ScrollView { id: inspector; objectName: "inventoryInspector"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; contentWidth: availableWidth
                    ColumnLayout { width: inspector.availableWidth-6; spacing: 10
                        readonly property var item: root.record||({photos:[],documents:[],forms:[],fields:[],pending:[],categories:[]})
                        id: sheet
                        readonly property var lab: item.lab||({})
                        Label { text: sheet.item.title||""; textFormat: Text.PlainText; color: Theme.ink; font.pixelSize: Theme.h2; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Caption { text: (sheet.item.collectionName||"")+" · "+(sheet.item.granularityNote||"") }
                        Rectangle { visible: sheet.item.photos.length>0; Layout.fillWidth: true; Layout.preferredHeight: 200; color: "transparent"
                            Thumb { anchors.fill: parent; attachment: sheet.item.photo||"" }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; Accessible.role: Accessible.Button; Accessible.name: qsTr("Ampliar fotografía principal"); onClicked: root.showPhoto(Math.max(0,sheet.item.photos.findIndex(p=>p.id===sheet.item.photo))) }
                        }
                        Flow { visible: sheet.item.photos.length>0; Layout.fillWidth: true; spacing: 6
                            Repeater { model: sheet.item.photos
                                delegate: Button { id: shot; required property var modelData; required property int index; width: 72; height: 60; padding: 0; Accessible.name: qsTr("Ver fotografía %1: %2").arg(index+1).arg(modelData.field); ToolTip.visible: hovered; ToolTip.text: modelData.field+" · "+modelData.name; onClicked: root.showPhoto(index)
                                    background: Item {}
                                    contentItem: Thumb { attachment: shot.modelData.id; border.width: shot.activeFocus?2:0; border.color: Theme.accent }
                                }
                            }
                        }
                        Caption { visible: sheet.item.photos.length===0; text: qsTr("Sin fotografías adjuntas a esta ficha.") }
                        InventoryCaptures { record: root.record; thumbs: root.thumbs; Layout.fillWidth: true }
                        Label { visible: sheet.item.pending.length>0; text: qsTr("Documentación pendiente: %1").arg(sheet.item.pending.join(", ")); textFormat: Text.PlainText; color: Theme.warning; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.caption }
                        Label { visible: !!root.record&&sheet.item.pending.length===0; text: qsTr("Datos principales completos"); color: Theme.success; font.pixelSize: Theme.caption }
                        Fact { name: qsTr("Procedencia"); value: [sheet.item.provenance,sheet.item.depth].filter(root.known).join(" · ")||qsTr("Sin registrar") }
                        Fact { name: qsTr("Dónde está"); value: (root.pathText(sheet.item.path)||qsTr("Sin envase"))+"\n"+root.place(sheet.item.location) }
                        Flow { visible: (sheet.item.path||[]).length>0; Layout.fillWidth: true; spacing: 4
                            Repeater { model: sheet.item.path||[]; delegate: ActionButton { required property var modelData; text: modelData.title; onClicked: root.openContainer(modelData.id) } }
                        }
                        Label { visible: !!sheet.lab.status; text: sheet.lab.statusName||""; color: Theme.warning; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Fact { name: qsTr("Ingresado en"); value: sheet.lab.entered||"" }
                        Fact { name: qsTr("Separado de"); value: sheet.lab.parentTitle||"" }
                        Repeater { model: sheet.lab.links||[]; delegate: ActionButton { required property var modelData; text: modelData.kind+" "+modelData.title+" ("+modelData.certainty+")"; textElide: Text.ElideRight; Layout.maximumWidth: sheet.width; onClicked: root.openRecord(modelData.record) } }
                        Fact { name: qsTr("Materia prima observada"); value: sheet.item.collection==="artefactos"?(root.known(sheet.item.material)?sheet.item.material:qsTr("Sin registrar")):"" }
                        Fact { name: qsTr("Clasificación"); value: root.known(sheet.item.classification)?sheet.item.classification:"" }
                        Fact { name: qsTr("Descripción"); value: root.known(sheet.item.description)?sheet.item.description:"" }
                        Fact { name: qsTr("Cantidad original"); value: !root.record?"":root.known(sheet.item.quantity)?String(sheet.item.quantity):qsTr("Sin registrar") }
                        Fact { name: qsTr("Desglose declarado"); value: root.categoryText(sheet.item.categories) }
                        Fact { name: qsTr("Estado del conteo"); value: sheet.item.quantityState||"" }
                        Fact { name: qsTr("Peso"); value: !root.record||sheet.item.collection==="artefactos"&&!root.known(sheet.item.weight)?"":root.weightText(sheet.item.weight) }
                        Fact { name: qsTr("Observaciones"); value: root.known(sheet.item.notes)?sheet.item.notes:"" }
                        Fact { name: qsTr("Identificador"); value: sheet.item.id||"" }
                        Flow { Layout.fillWidth: true; spacing: 6
                            ActionButton { text: qsTr("Trabajar en laboratorio…"); variant: "primary"; onClicked: root.labRequested({records:[sheet.item.id]},"move") }
                            ActionButton { text: qsTr("Asociar…"); onClicked: root.labRequested({records:[sheet.item.id],record:sheet.item.id},"link") }
                            ActionButton { text: qsTr("Abrir registro original…"); enabled: !inventory.busy; onClicked: root.recordRequested(sheet.item.id,sheet.item.row) }
                            ActionButton { text: qsTr("Etiqueta y QR…"); onClicked: root.labelRequested({id:sheet.item.label,payload:sheet.item.payload}) }
                        }
                        Label { visible: (sheet.lab.events||[]).length>0; text: qsTr("Recorrido en laboratorio"); color: Theme.ink; font.weight: Font.DemiBold }
                        Repeater { model: sheet.lab.events||[]; delegate: Caption { required property var modelData; text: String(modelData.at).slice(0,10)+" · "+modelData.name+(modelData.reverted?qsTr(" (revertido)"):"")+[modelData.moved,modelData.parts,modelData.reason,modelData.note,modelData.reference].filter(t=>t).map(t=>" · "+t).join("") } }
                        Caption { visible: !!sheet.item.source; text: sheet.item.source?qsTr("Importado de %1 el %2").arg(sheet.item.source.name).arg(String(sheet.item.source.at).slice(0,10)):"" }
                        Repeater { model: sheet.item.documents; delegate: ActionButton { required property var modelData; text: qsTr("Exportar adjunto: %1").arg(modelData.name); textElide: Text.ElideMiddle; Layout.maximumWidth: sheet.width; enabled: !modelData.missing&&!inventory.busy; onClicked: root.attachmentRequested(modelData.id) } }
                        Repeater { model: sheet.item.forms
                            delegate: ColumnLayout { id: formBlock; required property var modelData; Layout.fillWidth: true; spacing: 6
                                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.line }
                                Label { text: modelData.title; textFormat: Text.PlainText; color: Theme.ink; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                                Caption { text: qsTr("Ingresado el %1 · Versión %2").arg(String(formBlock.modelData.at).slice(0,10)).arg(formBlock.modelData.revision)+(formBlock.modelData.edits?qsTr(" · Corregido %1 veces").arg(formBlock.modelData.edits):"") }
                                Repeater { model: formBlock.modelData.fields; delegate: Fact { required property var modelData; name: modelData.label; value: root.known(modelData.value)?modelData.value:qsTr("Sin registrar") } }
                            }
                        }
                        Repeater { model: sheet.item.fields; delegate: Fact { required property var modelData; name: modelData.label; value: root.known(modelData.value)?modelData.value:qsTr("Sin registrar") } }
                    }
                }
            }
        }
    }

    Dialog { id: viewer; objectName: "inventoryPhotoViewer"; modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(1100,root.width); height: Math.min(740,root.height+60); standardButtons: Dialog.Close
        title: root.record?qsTr("%1 · Fotografía %2 de %3").arg(root.record.title).arg(root.photoIndex+1).arg(root.record.photos.length):""
        readonly property var entry: root.record&&root.record.photos[root.photoIndex]?root.record.photos[root.photoIndex]:({})
        onOpened: viewport.forceActiveFocus()
        contentItem: ColumnLayout { spacing: 8
            Flickable { id: viewport; objectName: "inventoryPhotoViewport"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; focus: true
                property real zoom: 1
                contentWidth: Math.max(width,width*zoom); contentHeight: Math.max(height,height*zoom); boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {} ScrollBar.horizontal: ScrollBar {}
                function reset() { zoom=1;contentX=0;contentY=0 }
                function scaleBy(factor, x, y) {
                    let next=Math.max(1,Math.min(8,zoom*factor));let ratio=next/zoom
                    let px=x===undefined?width/2:x;let py=y===undefined?height/2:y
                    let left=(contentX+px)*ratio-px;let top=(contentY+py)*ratio-py
                    zoom=next;contentX=Math.max(0,Math.min(left,contentWidth-width));contentY=Math.max(0,Math.min(top,contentHeight-height))
                }
                Keys.onPressed: event=>{
                    if(event.key===Qt.Key_Right)root.showPhoto(root.photoIndex+1)
                    else if(event.key===Qt.Key_Left)root.showPhoto(root.photoIndex-1)
                    else if(event.key===Qt.Key_Plus)scaleBy(1.25)
                    else if(event.key===Qt.Key_Minus)scaleBy(.8)
                    else return
                    event.accepted=true
                }
                Rectangle { width: viewport.contentWidth; height: viewport.contentHeight; color: Theme.surface2 }
                Image { id: large; objectName: "inventoryPhotoImage"; width: viewport.contentWidth; height: viewport.contentHeight; asynchronous: true; cache: false; fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(2400,2400); source: root.photo.url||"" }
                WheelHandler { acceptedDevices: PointerDevice.Mouse|PointerDevice.TouchPad; onWheel: event=>viewport.scaleBy(event.angleDelta.y>0?1.2:1/1.2,event.x-viewport.contentX,event.y-viewport.contentY) }
                BusyIndicator { anchors.centerIn: parent; visible: !root.photoError&&large.status!==Image.Ready }
                Label { visible: root.photoError.length>0; anchors.centerIn: parent; width: viewport.width-48; text: root.photoError; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter }
            }
            Caption { text: [viewer.entry.field,viewer.entry.name,root.photo.width?qsTr("%1 × %2 px").arg(root.photo.width).arg(root.photo.height):"",root.photo.format,root.known(root.photo.taken)?qsTr("Tomada: %1").arg(root.photo.taken):"",viewer.entry.at?qsTr("Ingresada: %1").arg(String(viewer.entry.at).slice(0,10)):"",viewer.entry.responseTitle].filter(root.known).join(" · ") }
            Flow { Layout.fillWidth: true; spacing: 6
                ActionButton { text: qsTr("Anterior"); enabled: root.photoIndex>0; onClicked: root.showPhoto(root.photoIndex-1) }
                ActionButton { text: qsTr("Siguiente"); enabled: !!root.record&&root.photoIndex+1<root.record.photos.length; onClicked: root.showPhoto(root.photoIndex+1) }
                ActionButton { text: qsTr("Acercar"); onClicked: viewport.scaleBy(1.25) }
                ActionButton { text: qsTr("Alejar"); onClicked: viewport.scaleBy(.8) }
                ActionButton { text: qsTr("Ajustar"); onClicked: viewport.reset() }
                ActionButton { text: qsTr("Exportar copia…"); enabled: !!viewer.entry.id&&!viewer.entry.missing&&!inventory.busy; onClicked: root.attachmentRequested(viewer.entry.id) }
                ActionButton { text: qsTr("Abrir ficha de origen…"); enabled: !!root.record&&!inventory.busy; onClicked: {viewer.close();root.recordRequested(root.record.id,root.record.row)} }
            }
        }
    }
}
