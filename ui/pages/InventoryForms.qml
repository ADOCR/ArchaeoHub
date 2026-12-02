import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../themes"
import "../components"

ColumnLayout {
    id: root
    objectName: "inventoryFormsWorkspace"
    spacing: 10
    property var forms: inventory.workspace.forms || []
    property string activeFormId: ""
    property string workspaceId: inventory.workspace.inventoryId||""
    onWorkspaceIdChanged: {answers={};activeFormId="";responses={rows:[]};selection={};qrPreview="";editor.close()}
    property var selectedForm: forms.find(f=>f.id===activeFormId)||forms[0]||({})
    property var responses: ({rows: []})
    property var selection: ({})
    property string qrPreview: ""
    property var answers: ({})
    property var draftFields: []
    property string editingId: ""
    property int editingRevision: 0
    property string editorError: ""
    property int fileFieldIndex: -1
    property string exportAction: ""
    property var exportValues: ({})
    property string exportSuffix: ""
    property var responseDetail: ({values: {}, attachments: []})
    readonly property var typeIds: ["text","textarea","email","number","select","radio","checkbox","file"]
    readonly property var typeNames: [qsTr("Texto corto"),qsTr("Texto largo"),qsTr("Correo"),qsTr("Número"),qsTr("Lista"),qsTr("Una opción"),qsTr("Casilla"),qsTr("Adjunto")]
    readonly property var mappingIds: ["","operacion","pozo","contexto","trinchera","unidad","nivel_std","prof_desde_cm","prof_hasta_cm","caja","bolsa_grande","bolsita","fecha","cantidad_original","comentarios_laboratorio","q_arc","q_arc_coc","q_cer","q_ind","q_lit","q_const","q_muestra","q_vidrio","collection_type","numero_especimen","numero_especimen_lab","numero_individuo","sexo","edad_estimada","descripcion_especimen","clasificacion_especimen","nombre_cientifico","nombre_comun","peso_g","radiometria","resultados_radiometria"]
    readonly property var mappingNames: [qsTr("Sólo formulario"),qsTr("Operación"),qsTr("Pozo"),qsTr("Contexto"),qsTr("Trinchera"),qsTr("Unidad"),qsTr("Nivel"),qsTr("Desde (cm)"),qsTr("Hasta (cm)"),qsTr("Caja"),qsTr("Bolsa grande"),qsTr("Bolsita"),qsTr("Fecha AAAA-MM-DD"),qsTr("Cantidad original"),qsTr("Comentarios"),qsTr("Arcilla"),qsTr("Arcilla cocida"),qsTr("Cerámica"),qsTr("Indeterminado"),qsTr("Lítica"),qsTr("Material constructivo"),qsTr("Muestra"),qsTr("Vidrio"),qsTr("Colección MNCR"),qsTr("Número de espécimen"),qsTr("Número de espécimen (laboratorio)"),qsTr("Número de individuo"),qsTr("Sexo"),qsTr("Edad estimada"),qsTr("Descripción del espécimen"),qsTr("Clasificación"),qsTr("Nombre científico"),qsTr("Nombre común"),qsTr("Peso (gramos)"),qsTr("Radiometría (Sí/No/Pendiente)"),qsTr("Resultados de radiometría")]

    function value(key, fallback) { return answers[key] === undefined ? fallback : answers[key] }
    function answer(key, value) { let copy=Object.assign({},answers);copy[key]=value;answers=copy }
    function fieldVisible(field, depth) {
        if(!field.visibleWhen)return true
        if((depth||0)>64)return false
        let parent=(selectedForm.fields||[]).find(f=>f.id===field.visibleWhen.field)
        return !!parent && fieldVisible(parent,(depth||0)+1) && value(field.visibleWhen.field,false)===field.visibleWhen.equals
    }
    function updateField(index, key, value) {
        draftFields[index][key]=value
        if(key==="type")draftFieldsChanged()
    }
    function moveField(index, direction) {
        let next=index+direction;if(next<0||next>=draftFields.length)return
        let copy=draftFields.slice();let field=copy.splice(index,1)[0];copy.splice(next,0,field);draftFields=copy
    }
    function edit(form) {
        editingId=form.id||"";editingRevision=form.revision||0;editorTitle.text=form.title||qsTr("Ingreso de materiales")
        editorSlug.text=form.slug||"ingreso-materiales";editorThanks.text=form.thankYou||qsTr("Ingreso guardado.")
        createsMaterial.checked=form.createMaterial===undefined?true:form.createMaterial
        draftFields=form.fields?JSON.parse(JSON.stringify(form.fields)):[
            {id:"operacion",label:qsTr("Operación"),type:"text",required:true,mapping:"operacion"},
            {id:"caja",label:qsTr("Caja"),type:"text",mapping:"caja"},
            {id:"bolsa",label:qsTr("Bolsa grande"),type:"text",mapping:"bolsa_grande"},
            {id:"bolsita",label:qsTr("Bolsita"),type:"text",mapping:"bolsita"},
            {id:"ceramica",label:qsTr("Cantidad de cerámica"),type:"number",mapping:"q_cer"}]
        editorError="";editor.open()
    }
    function loadResponses() {
        if(selectedForm.id)inventory.executeForm("forms.responses",{form:selectedForm.id,query:responseQuery.text,sort:responseSort.currentIndex===0?"newest":"oldest",page:0})
    }
    function exportTo(action, values, filters, suffix) {
        exportAction=action;exportValues=values;exportSuffix=suffix;saveFile.nameFilters=filters;saveFile.open()
    }
    function refreshPreview() {
        if(selection.id&&appearance.contrastValid)inventory.executeForm("labels.preview",{label:selection.id,foreground:appearance.foregroundColor.toString(),background:appearance.backgroundColor.toString(),rounded:rounded.checked})
    }
    function selectLabel(label) {
        selection=label;qrPreview=""
        if(appearance.contrastValid)refreshPreview();else inventory.executeForm("labels.resolve",{payload:label.payload})
    }
    function showTab(index) { tabs.currentIndex=index }
    function openEditor() { edit(selectedForm) }

    Label { text: qsTr("Fichas reutilizables y etiquetas que mantienen su identidad al mover el inventario."); color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
    TabBar { id: tabs; Layout.fillWidth: true
        TabButton { text: qsTr("Formularios"); contentItem: Label { text: parent.text; color: Theme.ink; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } background: Rectangle { color: parent.checked?Theme.accentSoft:Theme.surface2; radius: 8; border.color: Theme.line } }
        TabButton { text: qsTr("Respuestas"); onClicked: root.loadResponses(); contentItem: Label { text: parent.text; color: Theme.ink; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } background: Rectangle { color: parent.checked?Theme.accentSoft:Theme.surface2; radius: 8; border.color: Theme.line } }
        TabButton { text: qsTr("Envases y QR"); contentItem: Label { text: parent.text; color: Theme.ink; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } background: Rectangle { color: parent.checked?Theme.accentSoft:Theme.surface2; radius: 8; border.color: Theme.line } }
    }
    RowLayout { visible: tabs.currentIndex!==2; Layout.fillWidth: true
        Label { text: qsTr("Formulario"); color: Theme.body }
        ComboBox { id: formPicker; Layout.fillWidth: true; model: root.forms; textRole: "title"; enabled: !inventory.busy; currentIndex: Math.max(0,root.forms.findIndex(f=>f.id===root.activeFormId)); Accessible.name: qsTr("Formulario del inventario"); onActivated: {root.activeFormId=root.forms[currentIndex].id;root.answers={};root.responses={rows:[]};if(tabs.currentIndex===1)root.loadResponses()} }
        ActionButton { text: qsTr("Nuevo…"); enabled: !inventory.busy; onClicked: root.edit({}) }
    }
    Label { text: inventory.message; textFormat: Text.PlainText; color: inventory.error?Theme.error:Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.caption }
    RowLayout { visible: inventory.busy; Layout.fillWidth: true
        ProgressBar { indeterminate: true; Layout.fillWidth: true }
        ActionButton { text: qsTr("Cancelar"); onClicked: inventory.cancel() }
    }
    StackLayout { currentIndex: tabs.currentIndex; enabled: !inventory.busy; Layout.fillWidth: true; Layout.fillHeight: true
        ColumnLayout { spacing: 10
            Flow { Layout.fillWidth: true; spacing: 6
                ActionButton { text: qsTr("Editar campos…"); enabled: !!root.selectedForm.id&&!inventory.busy; onClicked: root.edit(root.selectedForm) }
                ActionButton { text: qsTr("Importar plantilla…"); enabled: !inventory.busy; onClicked: importTemplate.open() }
                ActionButton { text: qsTr("Exportar plantilla…"); enabled: !!root.selectedForm.id&&!inventory.busy; onClicked: root.exportTo("forms.exportTemplate",{form:root.selectedForm.id},[qsTr("Plantilla JSON (*.json)")],"json") }
                ActionButton { text: root.selectedForm.archived?qsTr("Reactivar"):qsTr("Archivar"); enabled: !!root.selectedForm.id&&!inventory.busy; onClicked: inventory.executeForm("forms.archive",{form:root.selectedForm.id,archived:!root.selectedForm.archived}) }
                ActionButton { text: qsTr("Respaldar inventario…"); enabled: !inventory.busy; onClicked: root.exportTo("forms.backup",{},[qsTr("Inventario con fichas y adjuntos (*.ahinv)")],"ahinv") }
            }
            Label { visible: !!root.selectedForm.id; text: qsTr("Identificador: %1 · Versión %2 · %3").arg(root.selectedForm.slug||"").arg(root.selectedForm.revision||1).arg(root.selectedForm.archived?qsTr("Archivado"):root.selectedForm.createMaterial?qsTr("Crea un material al guardar"):qsTr("Ficha independiente")); color: Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.caption }
            ScrollView { Layout.fillWidth: true; Layout.fillHeight: true; clip: true; contentWidth: availableWidth
                ColumnLayout { width: parent.width; spacing: 12
                    Label { visible: !root.selectedForm.id; text: qsTr("Crea una plantilla para ingresar materiales o registrar información adicional. Cada respuesta conservará los campos de su versión."); color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Repeater { model: root.selectedForm.fields||[]
                        delegate: ColumnLayout { id: fieldRow; required property var modelData; required property int index; Layout.fillWidth: true; visible: root.fieldVisible(modelData)
                            Label { text: fieldRow.modelData.label+(fieldRow.modelData.required?" *":""); textFormat: Text.PlainText; color: Theme.body; Layout.fillWidth: true; wrapMode: Text.Wrap }
                            Loader { Layout.fillWidth: true
                                sourceComponent: fieldRow.modelData.type==="textarea"?longInput:fieldRow.modelData.type==="checkbox"?checkInput:fieldRow.modelData.type==="file"?fileInput:fieldRow.modelData.type==="select"?selectInput:fieldRow.modelData.type==="radio"?radioInput:shortInput
                                Component { id: shortInput; AppField { text: root.value(fieldRow.modelData.id,""); Accessible.name: fieldRow.modelData.label; inputMethodHints: fieldRow.modelData.type==="number"?Qt.ImhFormattedNumbersOnly:fieldRow.modelData.type==="email"?Qt.ImhEmailCharactersOnly:Qt.ImhNone; onTextEdited: root.answer(fieldRow.modelData.id,text) } }
                                Component { id: longInput; TextArea { text: root.value(fieldRow.modelData.id,""); Accessible.name: fieldRow.modelData.label; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; color: Theme.ink; implicitHeight: 90; onTextChanged: if(activeFocus)root.answer(fieldRow.modelData.id,text) } }
                                Component { id: checkInput; CheckBox { text: qsTr("Sí"); Accessible.name: fieldRow.modelData.label; checked: root.value(fieldRow.modelData.id,false); onToggled: root.answer(fieldRow.modelData.id,checked) } }
                                Component { id: selectInput; ComboBox { model: fieldRow.modelData.options||[]; currentIndex: model.indexOf(root.value(fieldRow.modelData.id,"")); displayText: currentIndex<0?qsTr("Selecciona una opción"):currentText; Accessible.name: fieldRow.modelData.label; onActivated: root.answer(fieldRow.modelData.id,currentText)
                                    // Un campo obligatorio con una sola opción (p. ej. la colección fija de una ficha especializada) no debería obligar a abrir el menú para elegir la única posibilidad.
                                    Component.onCompleted: if((fieldRow.modelData.options||[]).length===1&&root.value(fieldRow.modelData.id,"")==="")root.answer(fieldRow.modelData.id,fieldRow.modelData.options[0])
                                } }
                                Component { id: radioInput; ColumnLayout { Repeater { model: fieldRow.modelData.options||[]; delegate: RadioButton { required property string modelData; text: modelData; checked: root.value(fieldRow.modelData.id,"")===modelData; onClicked: root.answer(fieldRow.modelData.id,modelData) } } } }
                                Component { id: fileInput; RowLayout { AppField { text: root.value(fieldRow.modelData.id,""); readOnly: true; Layout.fillWidth: true; Accessible.name: fieldRow.modelData.label }
                                    ActionButton { text: qsTr("Elegir…"); onClicked: {root.fileFieldIndex=fieldRow.index;attachmentFile.open()} }
                                    ActionButton { text: qsTr("Quitar"); onClicked: root.answer(fieldRow.modelData.id,"") }
                                } }
                            }
                        }
                    }
                    Label { text: qsTr("Datos y adjuntos se guardan en este inventario local. Máximo 10 MiB por archivo y 20 MiB por respuesta. Las cantidades vacías no se convierten en cero."); color: Theme.muted; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true }
                }
            }
            ActionButton { text: qsTr("Guardar respuesta"); variant: "primary"; enabled: !!root.selectedForm.id&&!root.selectedForm.archived&&!inventory.busy; onClicked: inventory.executeForm("forms.submit",{form:root.selectedForm.id,revision:root.selectedForm.revision,values:root.answers}) }
        }
        ColumnLayout {
            RowLayout { Layout.fillWidth: true
                AppField { id: responseQuery; Layout.fillWidth: true; placeholderText: qsTr("Buscar respuestas"); Accessible.name: qsTr("Buscar respuestas"); onAccepted: root.loadResponses() }
                ComboBox { id: responseSort; model: [qsTr("Más recientes"),qsTr("Más antiguas")]; Accessible.name: qsTr("Orden de respuestas"); onActivated: root.loadResponses() }
                ActionButton { text: qsTr("Buscar"); enabled: !inventory.busy; onClicked: root.loadResponses() }
                ActionButton { text: qsTr("Exportar…"); enabled: !!root.selectedForm.id&&!inventory.busy; onClicked: root.exportTo("forms.exportResponses",{form:root.selectedForm.id},[qsTr("CSV (*.csv)"),qsTr("Excel (*.xlsx)")],"csv") }
            }
            ListView { Layout.fillWidth: true; Layout.fillHeight: true; clip: true; model: root.responses.rows||[]; ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate { required property var modelData; width: ListView.view.width; height: 72
                    contentItem: ColumnLayout {
                        Label { text: modelData.at+qsTr(" · Versión %1").arg(modelData.revision); color: Theme.ink; Layout.fillWidth: true; elide: Text.ElideRight }
                        Label { text: Object.keys(modelData.values).slice(0,4).map(k=>k+": "+(typeof modelData.values[k]==="object"?qsTr("Adjunto"):modelData.values[k])).join(" · "); textFormat: Text.PlainText; color: Theme.muted; Layout.fillWidth: true; elide: Text.ElideRight }
                    }
                    onClicked: {root.responseDetail=modelData;responseDialog.open()}
                }
                Label { anchors.centerIn: parent; visible: parent.count===0; text: qsTr("No hay respuestas para esta búsqueda."); color: Theme.muted }
            }
            RowLayout { Layout.fillWidth: true
                ActionButton { text: qsTr("Anterior"); enabled: !inventory.busy&&(root.responses.page||0)>0; onClicked: inventory.executeForm("forms.responses",{form:root.selectedForm.id,query:responseQuery.text,sort:responseSort.currentIndex===0?"newest":"oldest",page:root.responses.page-1}) }
                Label { text: qsTr("%1 respuestas · Página %2 de %3").arg(root.responses.filtered||0).arg((root.responses.page||0)+1).arg(root.responses.pages||1); color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
                ActionButton { text: qsTr("Siguiente"); enabled: !inventory.busy&&(root.responses.page||0)+1<(root.responses.pages||1); onClicked: inventory.executeForm("forms.responses",{form:root.selectedForm.id,query:responseQuery.text,sort:responseSort.currentIndex===0?"newest":"oldest",page:root.responses.page+1}) }
            }
        }
        ColumnLayout {
            RowLayout { Layout.fillWidth: true
                AppField { id: scanCode; Layout.fillWidth: true; placeholderText: qsTr("Pega el código o usa un lector USB"); Accessible.name: qsTr("Código QR de inventario"); onAccepted: inventory.executeForm("labels.resolve",{payload:text}) }
                ActionButton { text: qsTr("Localizar"); enabled: !inventory.busy; onClicked: inventory.executeForm("labels.resolve",{payload:scanCode.text}) }
            }
            RowLayout { Layout.fillWidth: true
                AppField { id: labelQuery; Layout.fillWidth: true; placeholderText: qsTr("Buscar caja, bolsa o material"); Accessible.name: qsTr("Buscar etiquetas"); onAccepted: inventory.executeForm("labels.open",{labelQuery:text}) }
                ActionButton { text: qsTr("Buscar"); enabled: !inventory.busy; onClicked: inventory.executeForm("labels.open",{labelQuery:labelQuery.text}) }
            }
            RowLayout { Layout.fillWidth: true; Layout.fillHeight: true; spacing: 16
                ListView { Layout.preferredWidth: Math.max(180,root.width*.35); Layout.fillHeight: true; clip: true; model: inventory.workspace.labels||[]; ScrollBar.vertical: ScrollBar {}
                    delegate: ItemDelegate { required property var modelData; width: ListView.view.width; highlighted: root.selection.id===modelData.id; enabled: !inventory.busy
                        text: (modelData.kind==="container"?qsTr("Envase · "):qsTr("Material · "))+modelData.title
                        contentItem: Label { text: parent.text; textFormat: Text.PlainText; color: Theme.ink; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter }
                        background: Rectangle { color: parent.highlighted?Theme.accentSoft:parent.hovered?Theme.surface2:"transparent"; radius: 8 }
                        onClicked: root.selectLabel(modelData)
                    }
                    Label { visible: parent.count===0; anchors.centerIn: parent; width: parent.width; wrapMode: Text.Wrap; text: qsTr("Los envases y materiales aparecerán después del primer ingreso."); color: Theme.muted }
                }
                ScrollView { Layout.fillWidth: true; Layout.fillHeight: true; clip: true; contentWidth: availableWidth
                    ColumnLayout { width: parent.width; spacing: 10
                        Label { text: root.selection.title||qsTr("Selecciona un envase o material"); textFormat: Text.PlainText; color: Theme.ink; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label { text: root.selection.location?qsTr("Ubicación: %1").arg(root.selection.location):qsTr("Sin ubicación física registrada"); color: Theme.body; textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Image { objectName: "inventoryQrPreview"; source: root.qrPreview; Layout.preferredWidth: 210; Layout.preferredHeight: 210; fillMode: Image.PreserveAspectFit; smooth: false; visible: source.toString().length>0 }
                        AppField { text: root.selection.payload||""; readOnly: true; selectByMouse: true; Layout.fillWidth: true; Accessible.name: qsTr("Contenido de la etiqueta") }
                        Label { visible: root.selection.kind==="container"; text: qsTr("Depósito / estante / posición"); color: Theme.body }
                        AppField { id: physicalLocation; visible: root.selection.kind==="container"; text: root.selection.location||""; Layout.fillWidth: true; Accessible.name: qsTr("Ubicación física del envase") }
                        ActionButton { visible: root.selection.kind==="container"; text: qsTr("Guardar ubicación"); enabled: !inventory.busy; onClicked: inventory.executeForm("labels.location",{label:root.selection.id,location:physicalLocation.text}) }
                        QrAppearance { id: appearance; Layout.fillWidth: true; onAppearanceChanged: previewTimer.restart() }
                        CheckBox { id: rounded; text: qsTr("Esquinas suaves"); onToggled: previewTimer.restart() }
                        ActionButton { text: qsTr("Exportar QR…"); enabled: !!root.selection.id&&appearance.contrastValid&&!inventory.busy; onClicked: root.exportTo("labels.export",{label:root.selection.id,foreground:appearance.foregroundColor.toString(),background:appearance.backgroundColor.toString(),rounded:rounded.checked},[qsTr("PNG (*.png)"),qsTr("SVG (*.svg)")],"png") }
                        ActionButton { text: qsTr("Hoja imprimible…"); enabled: !!root.selection.id&&appearance.contrastValid&&!inventory.busy; onClicked: root.exportTo("labels.print",{labels:[root.selection.id],foreground:appearance.foregroundColor.toString(),background:appearance.backgroundColor.toString(),rounded:rounded.checked},[qsTr("Hoja imprimible HTML (*.html)")],"html") }
                        ActionButton { text: qsTr("Imprimir esta página de etiquetas…"); enabled: (inventory.workspace.labels||[]).length>0&&appearance.contrastValid&&!inventory.busy; onClicked: root.exportTo("labels.print",{labels:inventory.workspace.labels.map(v=>v.id),foreground:appearance.foregroundColor.toString(),background:appearance.backgroundColor.toString(),rounded:rounded.checked},[qsTr("Hoja imprimible HTML (*.html)")],"html") }
                        Repeater { model: root.selection.records||[]; delegate: Label { required property var modelData; text: qsTr("Op. %1 · Pozo %2 · Nivel %3 · %4 unidades").arg(modelData.operacion||"—").arg(modelData.pozo||"—").arg(modelData.nivel_std||"—").arg(modelData.cantidad_analisis===null?qsTr("pendiente"):modelData.cantidad_analisis||0); textFormat: Text.PlainText; color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true } }
                        Label { visible: root.selection.moreRecords||false; text: qsTr("Se muestran los primeros 100 materiales del envase."); color: Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label { text: qsTr("El QR contiene un identificador, no las coordenadas ni los datos del material. Se consulta aquí con el inventario abierto. No es un enlace web público ni requiere internet."); color: Theme.muted; wrapMode: Text.Wrap; font.pixelSize: Theme.caption; Layout.fillWidth: true }
                    }
                }
            }
            RowLayout { Layout.fillWidth: true
                ActionButton { text: qsTr("Anterior"); enabled: !inventory.busy&&(inventory.workspace.labelPage||0)>0; onClicked: inventory.executeForm("labels.open",{labelQuery:labelQuery.text,labelPage:inventory.workspace.labelPage-1}) }
                Label { text: qsTr("%1 etiquetas · Página %2 de %3").arg(inventory.workspace.labelTotal||0).arg((inventory.workspace.labelPage||0)+1).arg(inventory.workspace.labelPages||1); color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
                ActionButton { text: qsTr("Siguiente"); enabled: !inventory.busy&&(inventory.workspace.labelPage||0)+1<(inventory.workspace.labelPages||1); onClicked: inventory.executeForm("labels.open",{labelQuery:labelQuery.text,labelPage:inventory.workspace.labelPage+1}) }
            }
        }
    }

    Timer { id: previewTimer; interval: 350; onTriggered: {if(inventory.busy)restart();else root.refreshPreview()} }
    Connections { target: inventory
        function onCompleted(ok) {
            if(!ok)return
            let result=inventory.formResult
            if(result.savedForm){root.activeFormId=result.savedForm.id;root.answers={};editor.close()}
            if(result.submission){root.answers={}}
            if(result.responses)root.responses=result.responses
            if(result.selection){if(root.selection.id!==result.selection.id)root.qrPreview="";root.selection=result.selection}
            if(result.qrPreviewUrl)root.qrPreview=result.qrPreviewUrl
            if(inventory.operation==="labels.resolve")previewTimer.restart()
        }
    }
    FileDialog { id: importTemplate; title: qsTr("Importar plantilla"); nameFilters: [qsTr("Plantilla JSON (*.json)")]; onAccepted: inventory.executeForm("forms.importTemplate",{source:selectedFile.toString()}) }
    FileDialog { id: attachmentFile; title: qsTr("Seleccionar adjunto local, hasta 10 MiB"); onAccepted: {let fields=root.selectedForm.fields||[];if(root.fileFieldIndex>=0&&root.fileFieldIndex<fields.length)root.answer(fields[root.fileFieldIndex].id,inventory.localPath(selectedFile))} }
    FileDialog { id: saveFile; title: qsTr("Exportar sin reemplazar archivos"); fileMode: FileDialog.SaveFile; defaultSuffix: nameFilters.length>1&&selectedNameFilter.index===1?(root.exportAction==="labels.export"?"svg":"xlsx"):root.exportSuffix; onAccepted: {let parameters=Object.assign({},root.exportValues);parameters.output=selectedFile.toString();inventory.executeForm(root.exportAction,parameters)} }
    Dialog { id: responseDialog; title: qsTr("Respuesta conservada"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(650,root.width); height: Math.min(560,root.height); standardButtons: Dialog.Close
        contentItem: ScrollView { contentWidth: availableWidth; clip: true
            ColumnLayout { width: parent.width; spacing: 12
                Repeater { model: (root.responseDetail.fields||[]).filter(f=>root.responseDetail.values[f.id]!==undefined); delegate: Label { required property var modelData; text: modelData.label+": "+(root.responseDetail.values[modelData.id]===null?qsTr("Sin indicar"):typeof root.responseDetail.values[modelData.id]==="object"?root.responseDetail.values[modelData.id].name:root.responseDetail.values[modelData.id]); textFormat: Text.PlainText; color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true } }
                Repeater { model: root.responseDetail.attachments||[]; delegate: ActionButton { required property var modelData; text: qsTr("Exportar adjunto: %1").arg(modelData.name); enabled: !inventory.busy; onClicked: root.exportTo("forms.exportAttachment",{attachment:modelData.id},[qsTr("Todos los archivos (*)")],"") } }
            }
        }
    }
    Dialog { id: editor; title: root.editingId?qsTr("Editar plantilla"):qsTr("Nueva plantilla"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(880,root.width); height: Math.min(690,root.height); standardButtons: Dialog.Close
        contentItem: ColumnLayout { spacing: 8
            RowLayout { Layout.fillWidth: true
                ColumnLayout { Layout.fillWidth: true; Label { text: qsTr("Nombre"); color: Theme.body } AppField { id: editorTitle; Layout.fillWidth: true; Accessible.name: qsTr("Nombre de plantilla") } }
                ColumnLayout { Layout.fillWidth: true; Label { text: qsTr("Identificador estable"); color: Theme.body } AppField { id: editorSlug; readOnly: root.editingId.length>0; Layout.fillWidth: true; Accessible.name: qsTr("Identificador de plantilla") } }
            }
            CheckBox { id: createsMaterial; text: qsTr("Crear un material en el inventario con cada respuesta") }
            ListView { id: fieldList; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 10; model: root.draftFields; ScrollBar.vertical: ScrollBar {}
                delegate: ColumnLayout { required property var modelData; required property int index; width: ListView.view.width; spacing: 5
                    RowLayout { Layout.fillWidth: true
                        AppField { text: modelData.id; placeholderText: qsTr("ID sin espacios"); Accessible.name: qsTr("ID del campo %1").arg(index+1); Layout.preferredWidth: 145; onTextEdited: root.updateField(index,"id",text) }
                        AppField { objectName: "inventoryFieldLabel"+index; text: modelData.label; placeholderText: qsTr("Etiqueta"); Accessible.name: qsTr("Etiqueta del campo %1").arg(index+1); Layout.fillWidth: true; onTextEdited: root.updateField(index,"label",text) }
                        ActionButton { text: "↑"; Accessible.name: qsTr("Subir campo"); enabled: index>0; onClicked: root.moveField(index,-1) }
                        ActionButton { text: "↓"; Accessible.name: qsTr("Bajar campo"); enabled: index<root.draftFields.length-1; onClicked: root.moveField(index,1) }
                        ActionButton { text: qsTr("Quitar"); onClicked: {let copy=root.draftFields.slice();copy.splice(index,1);root.draftFields=copy} }
                    }
                    RowLayout { Layout.fillWidth: true
                        ComboBox { model: root.typeNames; currentIndex: root.typeIds.indexOf(modelData.type); Accessible.name: qsTr("Tipo de campo"); onActivated: root.updateField(index,"type",root.typeIds[currentIndex]) }
                        ComboBox { Layout.fillWidth: true; model: root.mappingNames; currentIndex: Math.max(0,root.mappingIds.indexOf(modelData.mapping||"")); Accessible.name: qsTr("Campo vinculado del inventario"); onActivated: root.updateField(index,"mapping",root.mappingIds[currentIndex]) }
                        CheckBox { text: qsTr("Obligatorio"); checked: modelData.required||false; onToggled: root.updateField(index,"required",checked) }
                    }
                    AppField { visible: modelData.type==="select"||modelData.type==="radio"; text: (modelData.options||[]).join(" | "); placeholderText: qsTr("Opciones separadas por | "); Accessible.name: qsTr("Opciones del campo"); Layout.fillWidth: true; onTextEdited: root.updateField(index,"options",text.split("|").map(v=>v.trim()).filter(v=>v.length>0)) }
                    RowLayout { Layout.fillWidth: true
                        Label { text: qsTr("Mostrar si (opcional)"); color: Theme.muted; font.pixelSize: Theme.caption }
                        AppField { text: (modelData.visibleWhen||{}).field||""; placeholderText: qsTr("ID de campo anterior"); Accessible.name: qsTr("Campo que controla visibilidad"); Layout.fillWidth: true; onTextEdited: {let condition=root.draftFields[index].visibleWhen||{};root.updateField(index,"visibleWhen",text?{field:text,equals:condition.equals===undefined?true:condition.equals}:null)} }
                        AppField { text: modelData.visibleWhen?String(modelData.visibleWhen.equals):""; placeholderText: qsTr("Opción, true o false"); Accessible.name: qsTr("Valor de la condición"); Layout.fillWidth: true; onTextEdited: {let condition=root.draftFields[index].visibleWhen;if(condition)root.updateField(index,"visibleWhen",{field:condition.field,equals:text==="true"?true:text==="false"?false:text})} }
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }
                }
            }
            RowLayout { Layout.fillWidth: true
                ActionButton { text: qsTr("Añadir campo"); enabled: root.draftFields.length<64; onClicked: {let copy=root.draftFields.slice();copy.push({id:"campo_"+Date.now(),label:qsTr("Nuevo campo"),type:"text",required:false});root.draftFields=copy;fieldList.positionViewAtEnd()} }
                AppField { id: editorThanks; Layout.fillWidth: true; placeholderText: qsTr("Mensaje al guardar"); Accessible.name: qsTr("Mensaje de confirmación") }
            }
            Label { text: inventory.error?inventory.message:qsTr("Para crear materiales, vincula un campo obligatorio a Operación. Las condiciones usan una lista, opción o casilla anterior."); textFormat: Text.PlainText; color: inventory.error?Theme.error:Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.caption }
            ActionButton { text: qsTr("Guardar plantilla"); variant: "primary"; enabled: !inventory.busy; onClicked: inventory.executeForm("forms.save",{id:root.editingId,revision:root.editingRevision,schema:{title:editorTitle.text,slug:editorSlug.text,createMaterial:createsMaterial.checked,thankYou:editorThanks.text,fields:root.draftFields}}) }
        }
    }
}
