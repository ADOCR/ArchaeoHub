import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../themes"
import "../components"

// Laboratorio: movimientos, descartes, situaciones y asociaciones. Todo queda en la bitácora.
ColumnLayout {
    id: root
    objectName: "inventoryLab"
    spacing: 8
    property var lab: ({})
    property var target: ({items: [], total: 0})
    property var request: ({})
    property var chosen: ({})
    property var links: []
    property var found: []
    property string other: ""
    property string pendingEvent: ""
    property string pendingStep: ""
    property bool waitingOpen: false
    readonly property var pages: lab.history || ({page: 0, pages: 1})
    readonly property var items: target.items || []
    readonly property var selected: items.filter(i=>chosen[i.id]===true)
    readonly property bool all: items.length>0&&selected.length===items.length&&items.length===target.total
    readonly property var one: selected.length===1?selected[0]:null
    readonly property var actionIds: ["move","natural","discard","situation","split","recount","reclassify","link"]
    readonly property var actionNames: [qsTr("Mover a otra caja o bolsa"),qsTr("No es material arqueológico"),qsTr("Solicitar descarte de material arqueológico"),qsTr("Registrar algo que pasó"),qsTr("Separar una parte"),qsTr("Anotar nuevo conteo o peso"),qsTr("Cambiar clasificación"),qsTr("Asociar con otro material")]
    readonly property string action: actionIds[actionBox.currentIndex]
    readonly property var situationIds: ["analysis","consumed","loan","returned","missing","found","delivered","broken","joined","late","label","contaminated","structure","note"]
    readonly property var situationNames: [qsTr("Sale a análisis"),qsTr("Se consumió en análisis"),qsTr("Sale en préstamo o a otro lugar"),qsTr("Regresa al laboratorio"),qsTr("No aparece"),qsTr("Apareció"),qsTr("Se entregó al museo"),qsTr("Se rompió"),qsTr("Se unieron o pegaron piezas"),qsTr("Apareció al lavar o procesar"),qsTr("Etiqueta perdida o ilegible"),qsTr("Contaminado o mezclado"),qsTr("Es parte de una estructura o rasgo"),qsTr("Otra observación")]
    readonly property string situation: situationIds[situationBox.currentIndex]
    readonly property var collectionIds: ["","fragmentaria","artefactos","humanos","fauna","botanica","carbon"]
    readonly property var collectionNames: [qsTr("Misma colección"),qsTr("Fragmentaria"),qsTr("Artefactos"),qsTr("Restos óseos humanos"),qsTr("Fauna"),qsTr("Muestras botánicas"),qsTr("Carbón vegetal")]
    readonly property var linkIds: ["inside","attached","beside","same","refit","other"]
    readonly property var certaintyIds: ["field","lab","doubt"]
    readonly property var categoryIds: ["q_arc","q_arc_coc","q_cer","q_ind","q_lit","q_const","q_muestra","q_vidrio"]
    readonly property var categoryNames: [qsTr("Arcilla"),qsTr("Arcilla cocida"),qsTr("Cerámica"),qsTr("Indeterminado"),qsTr("Lítica"),qsTr("Material constructivo"),qsTr("Muestra"),qsTr("Vidrio")]
    readonly property bool canPart: action==="natural"||action==="discard"||(action==="situation"&&situation!=="returned"&&situation!=="found")
    readonly property bool amounts: action==="split"||action==="recount"||(canPart&&partOnly.checked)
    readonly property bool reasonNeeded: ["natural","discard","split","reclassify"].indexOf(action)>=0||(action==="situation"&&["missing","note","contaminated","structure"].indexOf(situation)>=0)
    readonly property bool single: ["split","recount","reclassify","link"].indexOf(action)>=0||(canPart&&partOnly.checked)
    readonly property string databasePath: inventory.databasePath
    onDatabasePathChanged: {lab={};target={items:[],total:0};request={};chosen={};links=[];found=[];other="";clearFields()}
    onVisibleChanged: if(visible&&!lab.history)load()
    onOneChanged: {links=[];found=[];other=""}
    // Descartar o registrar algo sobre una caja entera siempre exige marcarlo de nuevo.
    onActionChanged: {error.text="";if(request.container!==undefined)chooseAll(action==="move");if(action==="link")searchLinks()}

    function load() {
        if(inventory.busy){waitingOpen=true;return}
        waitingOpen=false
        inventory.executeForm("lab.open",Object.assign({openDiscards:openOnly.checked},request))
    }
    // Llega desde el explorador: un envase con todo su contenido o un material.
    function work(values, name) {
        request=values;target={items:[],total:0};chosen={};links=[];found=[];other="";clearFields()
        actionBox.currentIndex=actionIds.indexOf(name||"move");load()
    }
    function clearFields() {
        for(let f of [destBox,destLarge,destSmall,reason,note,reference,quantity,weight,number,linkPart])f.text=""
        for(let i=0;i<counts.count;i++)counts.itemAt(i).value=""
        partOnly.checked=false;collectionBox.currentIndex=0;error.text=""
    }
    function toggle(id, on) { let copy=Object.assign({},chosen);copy[id]=on;chosen=copy;if(action==="move"&&request.container!==undefined)byRecord.checked=true }
    function chooseAll(on) { let copy={};if(on)for(let i of items)copy[i.id]=true;chosen=copy }
    function searchLinks() { if(one&&!inventory.busy)inventory.executeForm("lab.candidates",{record:one.id,query:linkQuery.text}) }
    function base() {
        let values={reason:reason.text,note:note.text,reference:reference.text,openDiscards:openOnly.checked}
        if(!lab.responsible)values.responsible=responsible.text
        return values
    }
    function problem() {
        if(!lab.responsible&&responsible.text.trim().length===0)return qsTr("Escribe una vez el nombre del arqueólogo a cargo.")
        let empties=action==="move"&&request.container!==undefined&&moveMode.mode!=="records"
        if(selected.length===0&&!empties)return qsTr("Marca al menos un material de la lista.")
        if(single&&selected.length!==1)return qsTr("Para esto marca un solo material.")
        if((action==="move"||action==="split")&&destBox.text.trim().length+destLarge.text.trim().length+destSmall.text.trim().length===0)return qsTr("Escribe la caja o bolsa de destino.")
        if(action==="link"&&!other)return qsTr("Elige el otro material.")
        if(reasonNeeded&&reason.text.trim().length===0)return qsTr("Escribe el motivo.")
        return ""
    }
    function destination() { return {caja:destBox.text,bolsa_grande:destLarge.text,bolsita:destSmall.text} }
    function destinationText() {
        let parts=[];if(destBox.text.trim())parts.push(qsTr("Caja %1").arg(destBox.text.trim()));if(destLarge.text.trim())parts.push(qsTr("Bolsa grande %1").arg(destLarge.text.trim()));if(destSmall.text.trim())parts.push(qsTr("Bolsita %1").arg(destSmall.text.trim()))
        return parts.join(" › ")
    }
    function countValues() {
        let values={};for(let i=0;i<counts.count;i++)if(counts.itemAt(i).value.trim().length>0)values[categoryIds[i]]=counts.itemAt(i).value.trim()
        return values
    }
    function summary() {
        let many=selected.length===1?selected[0].title:qsTr("%1 materiales").arg(selected.length);let part=canPart&&partOnly.checked?qsTr("Sólo una parte de: "):""
        if(action==="move"){
            if(moveMode.mode==="contents")return qsTr("Todo lo que hay en %1 pasará a %2. La procedencia y los códigos QR se conservan; el envase vacío quedará fuera de uso.").arg(target.title).arg(destinationText())
            if(moveMode.mode==="bag")return qsTr("%1, con todo su contenido y su mismo QR, pasará a %2.").arg(target.title).arg(destinationText())
            return qsTr("%1 pasará a %2. La procedencia se conserva.").arg(many).arg(destinationText())
        }
        if(action==="natural")return part+many+qsTr(": se anotará que no es material arqueológico. Nada se borra y se puede deshacer.")
        if(action==="discard")return part+many+qsTr(": quedará apartado hasta que anotes la autorización.")
        if(action==="situation")return part+many+": "+situationNames[situationBox.currentIndex]+"."
        if(action==="split")return qsTr("Una parte de %1 será un registro nuevo en %2, con la misma procedencia.").arg(many).arg(destinationText())
        if(action==="recount")return qsTr("Se actualizará el conteo de %1. El anterior queda en la bitácora.").arg(many)
        if(action==="reclassify")return qsTr("%1 cambiará de clasificación. La anterior queda en la bitácora.").arg(many)
        return qsTr("%1 quedará asociado con el material elegido.").arg(many)
    }
    function review() { error.text=problem();if(error.text.length===0)confirm.open() }
    function apply() {
        let values=base();let op=action
        if(action==="move"){
            values.destination=destination();values.mode=moveMode.mode
            if(moveMode.mode==="records")values.records=selected.map(i=>i.id);else values.container=request.container
        }else if(action==="link"){
            values.record=one.id;values.other=other;values.kind=linkIds[linkKind.currentIndex];values.certainty=certaintyIds[certainty.currentIndex];values.part=linkPart.text
        }else{
            values.records=selected.map(i=>i.id)
            if(amounts){values.counts=countValues();values.quantity=quantity.text;values.weight=weight.text}
            if(canPart)values.part=partOnly.checked
            if(action==="natural"||action==="discard"){op="discard";values.natural=action==="natural"}
            if(action==="situation")values.situation=situation
            if(action==="split"){values.destination=destination();values.collection=collectionIds[collectionBox.currentIndex];values.number=number.text}
            if(action==="reclassify"){values.collection=collectionIds[collectionBox.currentIndex];values.number=number.text}
        }
        inventory.executeForm("lab."+op,values)
    }
    function ask(event, step) { pendingEvent=event;pendingStep=step;stepReference.text="";stepReason.text="";stepError.text="";stepDialog.open() }
    function applyStep() {
        let values={reason:stepReason.text,openDiscards:openOnly.checked}
        if(pendingStep==="revert"||pendingStep==="unlink"||pendingStep==="rejected"){if(stepReason.text.trim().length===0){stepError.text=qsTr("Escribe el motivo.");return}}
        else if(stepReference.text.trim().length===0){stepError.text=qsTr("Escribe el número de resolución, oficio o acta.");return}
        stepDialog.close()
        if(pendingStep==="revert")inventory.executeForm("lab.revert",Object.assign(values,{event:pendingEvent}))
        else if(pendingStep==="unlink")inventory.executeForm("lab.unlink",Object.assign(values,{link:pendingEvent,record:one?one.id:""}))
        else inventory.executeForm("lab.resolve",Object.assign(values,{event:pendingEvent,step:pendingStep,reference:stepReference.text}))
    }

    Connections { target: inventory
        function onCompleted(ok) {
            if(inventory.operation.indexOf("lab.")===0){
                if(!ok){error.text=inventory.message;if(root.waitingOpen)Qt.callLater(root.load);return}
                let result=inventory.formResult.lab||{}
                // Se pidió otro material mientras esta consulta seguía en curso.
                if(root.waitingOpen){Qt.callLater(root.load);return}
                if(inventory.operation==="lab.candidates"){root.found=result.candidates||[];return}
                let copy=Object.assign({},root.lab,result);root.lab=copy
                if(result.links)root.links=result.links
                if(inventory.operation==="lab.open"){
                    let first=root.request.container===undefined
                    root.target=result.target;let marks={}
                    for(let i of result.target.items)if(first||root.action==="move")marks[i.id]=true
                    root.chosen=marks
                    if(root.action==="link"&&root.one)Qt.callLater(root.searchLinks)
                }else if(inventory.operation!=="lab.responsible"){
                    root.clearFields();root.other=""
                    Qt.callLater(root.load)
                }
            }else if(ok&&root.waitingOpen)Qt.callLater(root.load)
            // Un reajuste agrega un paso a la bitácora: se vuelve a leer al abrir esta pestaña.
            if(ok&&inventory.operation==="numbers.shift")root.lab=({})
        }
    }

    component Caption: Label { textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true }
    component Field: ColumnLayout { id: field
        property string name: ""
        default property alias content: slot.data
        spacing: 2; Layout.fillWidth: true
        Caption { text: field.name }
        ColumnLayout { id: slot; Layout.fillWidth: true }
    }

    RowLayout { Layout.fillWidth: true; spacing: 8
        Caption { text: root.lab.responsible?qsTr("Arqueólogo a cargo: %1").arg(root.lab.responsible):qsTr("Arqueólogo a cargo (se escribe una sola vez)") }
        AppField { id: responsible; objectName: "labResponsible"; visible: !root.lab.responsible||changeName.checked; Layout.preferredWidth: 260; Accessible.name: qsTr("Arqueólogo a cargo") }
        ActionButton { visible: responsible.visible; text: qsTr("Guardar"); enabled: !inventory.busy&&responsible.text.trim().length>0; onClicked: {changeName.checked=false;inventory.executeForm("lab.responsible",{responsible:responsible.text})} }
        ActionButton { id: changeName; visible: !!root.lab.responsible; checkable: true; text: qsTr("Cambiar"); onClicked: if(checked)responsible.text=root.lab.responsible }
    }
    TabBar { id: views; objectName: "labViews"; Layout.fillWidth: true
        TabButton { text: qsTr("Trabajar"); contentItem: Label { text: parent.text; color: Theme.ink; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } background: Rectangle { color: parent.checked?Theme.accentSoft:Theme.surface2; radius: 8; border.color: Theme.line } }
        TabButton { text: qsTr("Bitácora"); contentItem: Label { text: parent.text; color: Theme.ink; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } background: Rectangle { color: parent.checked?Theme.accentSoft:Theme.surface2; radius: 8; border.color: Theme.line } }
        TabButton { text: qsTr("Balance"); contentItem: Label { text: parent.text; color: Theme.ink; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } background: Rectangle { color: parent.checked?Theme.accentSoft:Theme.surface2; radius: 8; border.color: Theme.line } }
    }
    ProgressBar { opacity: inventory.busy?1:0; indeterminate: true; Layout.fillWidth: true; Layout.preferredHeight: 3 }
    StackLayout { currentIndex: views.currentIndex; enabled: !inventory.busy; Layout.fillWidth: true; Layout.fillHeight: true
        RowLayout { spacing: 14
            ColumnLayout { Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 520; spacing: 6
                Label { visible: root.items.length>0||!!root.target.title; text: root.target.title||qsTr("Materiales elegidos"); textFormat: Text.PlainText; color: Theme.ink; font.pixelSize: Theme.h2; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                RowLayout { visible: root.items.length>0; Layout.fillWidth: true
                    CheckBox { text: qsTr("Marcar todo"); checked: root.items.length>0&&root.selected.length===root.items.length; onClicked: root.chooseAll(checked) }
                    Caption { horizontalAlignment: Text.AlignRight; text: qsTr("%1 de %2 marcados").arg(root.selected.length).arg(root.target.total||0)+(root.target.total>root.items.length?qsTr(" · se muestran %1").arg(root.items.length):"") }
                }
                ListView { id: list; objectName: "labItems"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; model: root.items; spacing: 2; ScrollBar.vertical: ScrollBar {}
                    delegate: ItemDelegate { id: row; required property var modelData; width: list.width; implicitHeight: lines.implicitHeight+14; Accessible.name: modelData.title; onClicked: root.toggle(modelData.id,!root.chosen[modelData.id])
                        contentItem: RowLayout { spacing: 8
                            CheckBox { checked: root.chosen[row.modelData.id]===true; onClicked: root.toggle(row.modelData.id,checked); Accessible.name: row.modelData.title }
                            ColumnLayout { id: lines; Layout.fillWidth: true; spacing: 1
                                Label { text: row.modelData.title; textFormat: Text.PlainText; color: Theme.ink; elide: Text.ElideRight; Layout.fillWidth: true }
                                Caption { wrapMode: Text.NoWrap; elide: Text.ElideRight; text: row.modelData.container+" · "+row.modelData.amount }
                                Caption { visible: row.modelData.status.length>0; color: Theme.warning; text: row.modelData.statusName }
                            }
                        }
                    }
                    EmptyState { visible: root.items.length===0; anchors.centerIn: parent; width: parent.width-40; symbol: "box"; title: root.request.container!==undefined?qsTr("Este envase no tiene materiales"):qsTr("Elige con qué vas a trabajar"); description: qsTr("En «Localizar y explorar» lee una etiqueta o abre una caja, y pulsa «Trabajar en laboratorio…».") }
                }
            }
            ScrollView { id: panel; visible: root.request.container!==undefined||root.items.length>0; Layout.fillHeight: true; Layout.fillWidth: true; Layout.preferredWidth: 460; clip: true; contentWidth: availableWidth
                ColumnLayout { width: panel.availableWidth-8; spacing: 9
                    Field { name: qsTr("¿Qué vas a hacer?")
                        ComboBox { id: actionBox; objectName: "labAction"; Layout.fillWidth: true; model: root.actionNames; Accessible.name: qsTr("Acción de laboratorio") }
                    }
                    ColumnLayout { id: moveMode; visible: root.action==="move"&&root.request.container!==undefined; Layout.fillWidth: true; spacing: 0
                        readonly property string mode: !visible||byRecord.checked?"records":byBag.checked&&byBag.visible?"bag":"contents"
                        RadioButton { id: byContents; checked: true; text: qsTr("Todo su contenido; el envase queda fuera de uso") }
                        RadioButton { id: byBag; visible: !root.target.isBox; text: qsTr("La bolsa completa, con su misma etiqueta") }
                        RadioButton { id: byRecord; text: qsTr("Sólo lo marcado en la lista") }
                    }
                    Caption { visible: root.action==="move"&&root.target.isBox===true; text: qsTr("Si la caja sólo cambia de estante, usa «Etiqueta, QR y ubicación» en el explorador.") }
                    Field { visible: root.action==="move"||root.action==="split"; name: qsTr("Destino (llena lo que corresponda)")
                        RowLayout { Layout.fillWidth: true
                            AppField { id: destBox; objectName: "labDestination"; Layout.fillWidth: true; placeholderText: qsTr("Caja"); Accessible.name: qsTr("Caja de destino") }
                            AppField { id: destLarge; Layout.fillWidth: true; placeholderText: qsTr("Bolsa grande"); Accessible.name: qsTr("Bolsa grande de destino") }
                            AppField { id: destSmall; Layout.fillWidth: true; placeholderText: qsTr("Bolsita"); Accessible.name: qsTr("Bolsita de destino") }
                        }
                    }
                    Field { visible: root.action==="situation"; name: qsTr("¿Qué pasó?")
                        ComboBox { id: situationBox; Layout.fillWidth: true; model: root.situationNames; Accessible.name: qsTr("Qué pasó") }
                    }
                    CheckBox { id: partOnly; visible: root.canPart; text: qsTr("Sólo una parte del material marcado") }
                    Field { visible: root.action==="split"||root.action==="reclassify"; name: root.action==="split"?qsTr("Colección de la parte separada"):qsTr("Nueva colección")
                        ComboBox { id: collectionBox; Layout.fillWidth: true; model: root.collectionNames; Accessible.name: qsTr("Colección") }
                        AppField { id: number; Layout.fillWidth: true; placeholderText: collectionBox.currentIndex===2&&inventory.state.nextArtifact?qsTr("Número propio (siguiente de la serie: %1)").arg(inventory.state.nextArtifact):qsTr("Número propio, si lo tiene"); Accessible.name: qsTr("Número propio") }
                    }
                    Caption { visible: root.amounts; text: root.action==="recount"?qsTr("Escribe sólo lo que contaste o pesaste."):qsTr("Si no se contó, deja las cantidades vacías.") }
                    GridLayout { visible: root.amounts&&!!root.one&&(root.action==="recount"?root.one.collection==="fragmentaria":root.one.categories.length>0); Layout.fillWidth: true; columns: 2; columnSpacing: 8
                        Repeater { id: counts; model: root.categoryNames
                            delegate: Field { required property string modelData; required property int index; property alias value: input.text; name: modelData
                                visible: !!root.one&&(root.action==="recount"||root.one.categories.indexOf(root.categoryIds[index])>=0)
                                AppField { id: input; Layout.fillWidth: true; Accessible.name: modelData; inputMethodHints: Qt.ImhDigitsOnly }
                            }
                        }
                    }
                    RowLayout { visible: root.amounts; Layout.fillWidth: true
                        AppField { id: quantity; Layout.fillWidth: true; placeholderText: qsTr("Cantidad total"); Accessible.name: qsTr("Cantidad total") }
                        AppField { id: weight; Layout.fillWidth: true; placeholderText: qsTr("Peso en gramos"); Accessible.name: qsTr("Peso en gramos") }
                    }
                    ColumnLayout { visible: root.action==="link"; Layout.fillWidth: true; spacing: 8
                        Caption { visible: !root.one; text: qsTr("Marca un solo material para asociarlo.") }
                        Field { name: qsTr("Este material está…")
                            ComboBox { id: linkKind; Layout.fillWidth: true; model: [qsTr("Dentro de"),qsTr("Adherido a"),qsTr("Junto a"),qsTr("Misma muestra o pieza que"),qsTr("Remonta con"),qsTr("Asociado con")]; Accessible.name: qsTr("Tipo de asociación") }
                        }
                        RowLayout { Layout.fillWidth: true
                            AppField { id: linkQuery; Layout.fillWidth: true; placeholderText: qsTr("Buscar el otro material"); onAccepted: root.searchLinks(); Accessible.name: qsTr("Buscar el otro material") }
                            ActionButton { text: qsTr("Buscar"); enabled: !!root.one; onClicked: root.searchLinks() }
                        }
                        ListView { id: candidates; objectName: "labCandidates"; Layout.fillWidth: true; Layout.preferredHeight: Math.min(200,contentHeight); clip: true; model: root.found; ScrollBar.vertical: ScrollBar {}
                            delegate: RadioButton { required property var modelData; width: candidates.width; checked: root.other===modelData.id; text: modelData.title+(modelData.near?qsTr(" · mismo contexto"):""); onClicked: root.other=modelData.id }
                        }
                        Field { name: qsTr("¿Cómo se sabe?")
                            ComboBox { id: certainty; Layout.fillWidth: true; model: [qsTr("Observado en campo"),qsTr("Observado en laboratorio"),qsTr("Por confirmar")]; Accessible.name: qsTr("Cómo se sabe") }
                        }
                        AppField { id: linkPart; Layout.fillWidth: true; placeholderText: qsTr("¿Con qué parte? (opcional)"); Accessible.name: qsTr("Parte asociada") }
                    }
                    Field { visible: root.action!=="link"; name: root.reasonNeeded?qsTr("Motivo (necesario)"):qsTr("Motivo (opcional)")
                        AppField { id: reason; objectName: "labReason"; Layout.fillWidth: true; maximumLength: 300; Accessible.name: qsTr("Motivo") }
                    }
                    Field { name: qsTr("Nota (opcional): por ejemplo, parte de una estructura")
                        AppField { id: note; Layout.fillWidth: true; maximumLength: 4000; Accessible.name: qsTr("Nota") }
                    }
                    Field { visible: root.action==="discard"||root.action==="situation"; name: qsTr("Oficio, acta o permiso (opcional)")
                        AppField { id: reference; Layout.fillWidth: true; maximumLength: 300; Accessible.name: qsTr("Documento de referencia") }
                    }
                    Caption { visible: !!root.one&&root.one.imported&&["split","recount","reclassify"].indexOf(root.action)>=0; color: Theme.warning; text: qsTr("Este material viene de una tabla importada: aquí sólo se mueve, se descarta o se registra lo que pasó.") }
                    Label { id: error; objectName: "labError"; visible: text.length>0; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    ActionButton { objectName: "labReview"; text: qsTr("Revisar y guardar…"); variant: "primary"; onClicked: root.review() }
                    Repeater { model: root.action==="link"?root.links:[]
                        delegate: RowLayout { id: linkRow; required property var modelData; Layout.fillWidth: true
                            Caption { text: linkRow.modelData.kind+" "+linkRow.modelData.title+" · "+linkRow.modelData.certainty }
                            ActionButton { text: qsTr("Anular…"); onClicked: root.ask(linkRow.modelData.id,"unlink") }
                        }
                    }
                }
            }
        }
        ColumnLayout { spacing: 6
            CheckBox { id: openOnly; text: qsTr("Sólo descartes por resolver"); onToggled: root.load() }
            ListView { id: log; objectName: "labHistory"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 6; model: (root.lab.history||{}).rows||[]; ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle { id: entry; required property var modelData; width: log.width-12; implicitHeight: body.implicitHeight+20; radius: 8; color: Theme.content; border.color: Theme.line; opacity: modelData.reverted?.7:1
                    ColumnLayout { id: body; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10; spacing: 3
                        RowLayout { Layout.fillWidth: true
                            Label { text: entry.modelData.name+(entry.modelData.reverted?qsTr(" · revertido"):""); textFormat: Text.PlainText; color: Theme.ink; font.weight: Font.DemiBold; Layout.fillWidth: true; wrapMode: Text.Wrap }
                            Caption { Layout.fillWidth: false; text: new Date(entry.modelData.at).toLocaleString(Qt.locale(),Locale.ShortFormat) }
                        }
                        Caption { color: Theme.body; text: [entry.modelData.summary,entry.modelData.moved,entry.modelData.parts].filter(t=>t).join(" · ") }
                        Caption { visible: text.length>0; text: [entry.modelData.reason,entry.modelData.note,entry.modelData.reference].filter(t=>t).join(" · ") }
                        Caption { text: entry.modelData.responsible+(entry.modelData.reverted?qsTr(" · Motivo de la reversión: %1").arg(entry.modelData.reverted.reason):"") }
                        Flow { visible: !entry.modelData.reverted; Layout.fillWidth: true; spacing: 6
                            ActionButton { visible: entry.modelData.step==="discard_proposed"; text: qsTr("Anotar autorización…"); onClicked: root.ask(entry.modelData.id,"authorized") }
                            ActionButton { visible: entry.modelData.step==="discard_authorized"; text: qsTr("Anotar descarte realizado…"); onClicked: root.ask(entry.modelData.id,"executed") }
                            ActionButton { visible: entry.modelData.step==="discard_proposed"||entry.modelData.step==="discard_authorized"; text: qsTr("No se descarta…"); onClicked: root.ask(entry.modelData.id,"rejected") }
                            ActionButton { visible: entry.modelData.canRevert; text: qsTr("Deshacer…"); onClicked: root.ask(entry.modelData.id,"revert") }
                        }
                    }
                }
                EmptyState { visible: log.count===0; anchors.centerIn: parent; width: parent.width-40; symbol: "info"; title: qsTr("Todavía no hay pasos"); description: qsTr("Cada movimiento, descarte o cambio quedará aquí con su fecha y motivo.") }
            }
            RowLayout { visible: root.pages.pages>1; Layout.fillWidth: true
                ActionButton { text: qsTr("Más recientes"); enabled: root.pages.page>0; onClicked: inventory.executeForm("lab.open",Object.assign({openDiscards:openOnly.checked,historyPage:root.pages.page-1},root.request)) }
                Caption { horizontalAlignment: Text.AlignHCenter; text: qsTr("Página %1 de %2").arg(root.pages.page+1).arg(root.pages.pages) }
                ActionButton { text: qsTr("Anteriores"); enabled: root.pages.page+1<root.pages.pages; onClicked: inventory.executeForm("lab.open",Object.assign({openDiscards:openOnly.checked,historyPage:root.pages.page+1},root.request)) }
            }
            Label { visible: error.text.length>0; text: error.text; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
        ScrollView { id: balanceScroll; objectName: "labBalance"; clip: true; contentWidth: availableWidth
            ColumnLayout { width: balanceScroll.availableWidth-8; spacing: 10
                Label { text: qsTr("Dónde quedó cada registro. Las piezas se suman sólo si alguien las contó."); color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
                Repeater { model: (root.lab.balance||{}).collections||[]
                    delegate: Rectangle { id: card; required property var modelData; Layout.fillWidth: true; implicitHeight: cardBody.implicitHeight+20; radius: 8; color: Theme.content; border.color: Theme.line
                        ColumnLayout { id: cardBody; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10; spacing: 3
                            Label { text: card.modelData.collection; color: Theme.ink; font.weight: Font.DemiBold }
                            Caption { text: qsTr("%1 registros ingresados").arg(card.modelData.entered)+(card.modelData.separated?qsTr(" · %1 separados después").arg(card.modelData.separated):"") }
                            Repeater { model: card.modelData.status; delegate: RowLayout { id: statusRow; required property var modelData; Layout.fillWidth: true
                                Label { text: statusRow.modelData.name; color: Theme.body; Layout.fillWidth: true; wrapMode: Text.Wrap }
                                Label { text: statusRow.modelData.count; color: Theme.ink; font.weight: Font.DemiBold } } }
                            Caption { text: qsTr("Piezas contadas que quedan: %1 · registros sin contar: %2").arg(card.modelData.counted).arg(card.modelData.uncounted) }
                        }
                    }
                }
                Repeater { model: (root.lab.balance||{}).partial||[]; delegate: Caption { required property var modelData; text: qsTr("Salidas de sólo una parte — %1: %2 piezas contadas, %3 partes sin contar").arg(modelData.name).arg(modelData.counted).arg(modelData.uncounted) } }
            }
        }
    }

    Dialog { id: confirm; objectName: "labConfirm"; title: qsTr("Revisa antes de guardar"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(560,root.width); 
        contentItem: ColumnLayout { spacing: 8
            Label { text: confirm.opened||confirm.visible?root.summary():""; textFormat: Text.PlainText; color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Caption { visible: reason.text.length>0; text: qsTr("Motivo: %1").arg(reason.text) }
            RowLayout { Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                ActionButton { text: qsTr("Volver"); onClicked: confirm.close() }
                ActionButton { text: qsTr("Guardar"); variant: "primary"; enabled: !inventory.busy; onClicked: {confirm.close();root.apply()} }
            }
        }
    }
    Dialog { id: stepDialog; modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(520,root.width); closePolicy: Popup.CloseOnEscape
        title: ({authorized:qsTr("Anotar autorización"),executed:qsTr("Anotar descarte realizado"),rejected:qsTr("No se descarta"),revert:qsTr("Deshacer este paso"),unlink:qsTr("Anular asociación")})[root.pendingStep]||""
        contentItem: ColumnLayout { spacing: 8
            Label { visible: root.pendingStep==="executed"; text: qsTr("Un descarte realizado ya no se puede deshacer."); color: Theme.warning; wrapMode: Text.Wrap; Layout.fillWidth: true }
            AppField { id: stepReference; visible: root.pendingStep==="authorized"||root.pendingStep==="executed"; Layout.fillWidth: true; placeholderText: qsTr("Número de resolución, oficio o acta"); Accessible.name: qsTr("Documento") }
            AppField { id: stepReason; Layout.fillWidth: true; placeholderText: stepReference.visible?qsTr("Nota (opcional)"):qsTr("Motivo"); Accessible.name: qsTr("Motivo") }
            Label { id: stepError; visible: text.length>0; color: Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true }
            RowLayout { Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                ActionButton { text: qsTr("Cancelar"); onClicked: stepDialog.close() }
                ActionButton { text: qsTr("Guardar"); variant: "primary"; onClicked: root.applyStep() }
            }
        }
    }
}
