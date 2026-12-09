import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../themes"
import "../components"
ColumnLayout {
    id: page; objectName: "pdfWorkspace"; spacing: 10
    property string selectedId: ""
    readonly property var selectedDocument: pdfWorkspace.documents.find(row=>row.id===selectedId)||({})
    property string activeStore: pdfWorkspace.storePath
    onActiveStoreChanged: {selectedId="";selectedIds=[];fields=[]}
    property var selectedIds: []
    property string selectedSession: ""
    property url restoreArchive
    property int previewPage: 1
    property var zone: [0.1,0.1,0.8,0.1]
    property var fields: []
    onSelectedIdChanged: {fields=[];accepted.checked=false}
    readonly property var actions: ["merge","split","reorder","rotate","compress","watermark","annotate","redact","ocr","office","invite"]
    function request() {
        const action=actions[operation.currentIndex]
        if(action==="office") { pdfWorkspace.execute("office",{document:selectedId,warningsAccepted:accepted.checked,options:{executable:officePath.text}});return }
        if(action==="invite") { pdfWorkspace.execute("invite",{document:selectedId,options:{fields:fields,acknowledged:accepted.checked}});return }
        let options={action:action,pages:pages.text,text:mark.text,rect:zone,angle:[90,180,270][angle.currentIndex],quality:small.checked?"small":"lossless",language:["spa+eng","spa","eng"][language.currentIndex],separate:separate.checked}
        if(action==="redact") options.regions=[{page:previewPage,rect:zone}]
        pdfWorkspace.execute("transform",{documents:action==="merge"?selectedIds:[selectedId],options:options,warningsAccepted:accepted.checked})
    }
    property bool advanced: false
    // Operaciones que usan la zona dibujada sobre la página.
    readonly property bool usesZone: [5,6,7,10].indexOf(operation.currentIndex)>=0
    // Versiones antiguas cortaron «.pdf» en nombres largos: se muestra sin renombrar nada en el almacén.
    function shownName(row) { const name=row.name||"";return row.isPdf===true&&!name.toLowerCase().endsWith(".pdf")?name+".pdf":name }
    function shortName(id) { const row=pdfWorkspace.documents.find(v=>v.id===id);return row?shownName(row):"" }
    function origin(row) {
        let parents=[];try{parents=JSON.parse(row.parents||"[]")}catch(error){}
        const name=parents.length?shortName(parents[0]):""
        return name?qsTr("Sale de: %1").arg(name):""
    }
    // Primera razón que impide continuar; el botón y el aviso salen de aquí y no pueden contradecirse.
    readonly property string blocker: {
        if(pdfWorkspace.busy)return qsTr("Espera a que termine la tarea en curso.")
        const index=operation.currentIndex
        if(index===0){
            if(selectedIds.length<2)return qsTr("Marca con la casilla 2 o más PDF en la lista; se unen en el orden en que los marcas.")
            if(selectedIds.some(id=>{const row=pdfWorkspace.documents.find(v=>v.id===id);return !row||row.isPdf!==true||row.state!=="available"||row.expired}))return qsTr("Sólo se pueden unir PDF disponibles. Quita la marca a los demás; los de Office conviértelos primero con «Office a PDF».")
        }
        else{
            if(selectedId.length===0)return qsTr("Elige un documento en la lista.")
            if(selectedDocument.state!=="available"||selectedDocument.expired)return qsTr("Ese documento ya no está disponible. Elige otro.")
            if(index===9&&selectedDocument.isPdf===true)return qsTr("«Office a PDF» necesita un documento de Word, Excel o presentación.")
            if(index!==9&&selectedDocument.isPdf!==true)return qsTr("Ese archivo no es un PDF. Primero usa «Office a PDF».")
            if(index===10&&fields.length===0)return qsTr("Añade al menos un campo de firma.")
        }
        if(!accepted.checked)return qsTr("Marca la casilla de las advertencias (se vuelve a pedir al cambiar de documento).")
        return ""
    }
    Component.onCompleted: pdfWorkspace.refresh()
    Connections { target: pdfWorkspace
        function onCompleted(ok) {
            if(!ok||!pdfWorkspace.result.outputs||pdfWorkspace.result.outputs.length===0)return
            const document=pdfWorkspace.result.outputs[0]
            page.selectedId=document.id;page.previewPage=1
            if(document.isPdf===true)Qt.callLater(function(){
                if(!pdfWorkspace.busy&&page.selectedId===document.id)pdfWorkspace.execute("preview",{document:document.id,page:1})
            })
        }
    }
    GlassSurface { Layout.fillWidth: true; implicitHeight: controls.implicitHeight+20
        Flow { id: controls; anchors.fill: parent; anchors.margins: 10; spacing: 8
            ActionButton { text: qsTr("Añadir documentos…"); symbol: "plus"; enabled: !pdfWorkspace.busy; onClicked: inputs.open() }
            ActionButton { text: qsTr("Guardar una copia…"); enabled: !pdfWorkspace.busy&&selectedId.length>0; onClicked: output.open() }
            ActionButton { text: qsTr("Más ▾"); enabled: !pdfWorkspace.busy; onClicked: more.open()
                Menu { id: more; y: parent.height+4; width: 270
                    MenuItem { text: qsTr("Actualizar la lista"); onTriggered: pdfWorkspace.refresh() }
                    MenuItem { text: qsTr("Cambiar la carpeta de copias…"); onTriggered: store.open() }
                    MenuItem { text: qsTr("Hacer un respaldo…"); onTriggered: backup.open() }
                    MenuItem { text: qsTr("Restaurar un respaldo…"); onTriggered: restoreFile.open() }
                    MenuItem { text: qsTr("Ver historial"); onTriggered: pdfWorkspace.execute("history") }
                }
            }
            ActionButton { text: qsTr("Cancelar"); visible: pdfWorkspace.busy; onClicked: pdfWorkspace.cancel() }
        }
    }
    Label { text: qsTr("Uso personal y de bajo riesgo. Las marcas de firma no verifican identidad ni son firmas cualificadas. Revisa cada resultado; este flujo no está destinado a trámites regulados."); color: Theme.warning; wrapMode: Text.Wrap; Layout.fillWidth: true; Layout.minimumWidth: 0; font.pixelSize: Theme.caption }
    Label { text: qsTr("Los documentos se copian a una carpeta de tu equipo; tus originales no se tocan."); color: Theme.muted; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true; Layout.minimumWidth: 0 }
    Frame { visible: pdfWorkspace.lastExportPath.length>0; Layout.fillWidth: true
        contentItem: ColumnLayout {
            Label { text: qsTr("Última copia exportada"); color: Theme.ink; font.bold: true }
            TextArea { objectName: "pdfExportPath"; Layout.fillWidth: true; readOnly: true; selectByMouse: true; text: pdfWorkspace.lastExportPath; textFormat: TextEdit.PlainText; wrapMode: TextEdit.WrapAnywhere; color: Theme.body; background: null }
            RowLayout {
                ActionButton { objectName: "pdfOpenExport"; text: qsTr("Abrir copia exportada"); visible: pdfWorkspace.lastExportPath.toLowerCase().endsWith(".pdf"); onClicked: pdfWorkspace.showExport() }
                ActionButton { text: qsTr("Mostrar carpeta de exportación"); onClicked: pdfWorkspace.showExport(true) }
            }
        }
    }
    SplitView { Layout.fillWidth: true; Layout.fillHeight: true; orientation: Qt.Horizontal
        ColumnLayout { SplitView.preferredWidth: 290; SplitView.minimumWidth: 220
            Label { text: qsTr("Tus documentos · marcados: %1").arg(page.selectedIds.length); color: Theme.ink }
            ListView { id: documents; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; model: pdfWorkspace.documents; ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate { id: documentRow; required property var modelData; enabled: !pdfWorkspace.busy; width: ListView.view.width; height: Math.max(88,implicitContentHeight+16); highlighted: page.selectedId===modelData.id
                    background: Rectangle { color: documentRow.highlighted?Theme.accentSoft:documentRow.hovered?Theme.surface2:"transparent"; radius: 8 }
                    contentItem: RowLayout {
                        CheckBox { checked: page.selectedIds.indexOf(modelData.id)>=0; enabled: !pdfWorkspace.busy&&modelData.state==="available"&&!modelData.expired; onToggled: { let ids=page.selectedIds.slice();if(checked&&ids.indexOf(modelData.id)<0)ids.push(modelData.id);else if(!checked)ids=ids.filter(v=>v!==modelData.id);page.selectedIds=ids } }
                        ColumnLayout { Layout.fillWidth: true
                            Label { text: page.shownName(modelData); textFormat: Text.PlainText; color: Theme.ink; wrapMode: Text.WrapAnywhere; maximumLineCount: 2; elide: Text.ElideRight; Layout.fillWidth: true }
                            Label { text: (modelData.state==="deleted"?qsTr("Eliminado"):modelData.expired?qsTr("Caducado"):modelData.kind==="original"?qsTr("Original"):qsTr("Resultado"))+" · "+new Date(modelData.created.slice(0,19)+"Z").toLocaleString(Qt.locale(),"dd/MM/yyyy HH:mm")+" · "+qsTr("%1 KB").arg(Math.ceil(modelData.bytes/1024)); color: Theme.muted; font.pixelSize: Theme.caption; Layout.fillWidth: true; elide: Text.ElideRight }
                            Label { visible: text.length>0; text: page.origin(modelData); textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: Theme.caption; Layout.fillWidth: true; elide: Text.ElideMiddle }
                        }
                    }
                    onClicked: { page.selectedId=modelData.id;page.previewPage=1;if(modelData.isPdf===true&&modelData.state==="available"&&!modelData.expired)pdfWorkspace.execute("preview",{document:page.selectedId,page:1}) }
                }
                Label { anchors.centerIn: parent; visible: documents.count===0; text: qsTr("Añade un documento para empezar.\nTus originales no se modifican."); color: Theme.muted; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; width: parent.width }
            }
            ActionButton { text: qsTr("Borrar esta copia…"); enabled: page.selectedId.length>0&&!pdfWorkspace.busy; onClicked: remove.open() }
        }
        ScrollView { id: editorScroll; SplitView.fillWidth: true; clip: true
            ColumnLayout { width: editorScroll.availableWidth; spacing: 10
                Label { text: page.shownName(page.selectedDocument)||qsTr("Elige un documento en la lista"); textFormat: Text.PlainText; font.bold: true; color: Theme.ink; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                RowLayout { visible: page.selectedId.length>0; Layout.fillWidth: true
                    ActionButton { objectName: "pdfOpenDocument"; text: qsTr("Abrir PDF"); enabled: !pdfWorkspace.busy&&page.selectedDocument.state==="available"&&!page.selectedDocument.expired&&page.selectedDocument.isPdf===true; onClicked: pdfWorkspace.showDocument(page.selectedId) }
                    ActionButton { objectName: "pdfShowFolder"; text: qsTr("Mostrar en carpeta"); enabled: !pdfWorkspace.busy&&page.selectedDocument.state==="available"&&!page.selectedDocument.expired; onClicked: pdfWorkspace.showDocument(page.selectedId,true) }
                }
                Label { text: qsTr("¿Qué quieres hacer?"); color: Theme.ink; font.weight: Font.DemiBold }
                ComboBox { id: operation; Layout.fillWidth: true; Accessible.name: qsTr("¿Qué quieres hacer?"); model: [qsTr("Unir varios PDF en uno"),qsTr("Dividir o extraer páginas"),qsTr("Reordenar páginas"),qsTr("Girar páginas"),qsTr("Comprimir PDF"),qsTr("Poner marca de agua"),qsTr("Anotar PDF"),qsTr("Eliminar contenido de una zona"),qsTr("Hacer buscable un escaneo (OCR)"),qsTr("Office a PDF"),qsTr("Preparar firmas básicas")] }
                // El orden en que se marcan es el orden de las páginas en el PDF unido.
                Repeater { model: operation.currentIndex===0?page.selectedIds:[]
                    delegate: Label { required property string modelData; required property int index; text: (index+1)+". "+page.shortName(modelData); textFormat: Text.PlainText; color: Theme.body; font.pixelSize: Theme.caption; Layout.fillWidth: true; elide: Text.ElideMiddle }
                }
                AppField { id: pages; Layout.fillWidth: true; placeholderText: qsTr("Páginas: 1,3,5-8 · vacío = todas"); visible: operation.currentIndex!==0&&operation.currentIndex<8 }
                CheckBox { id: separate; text: qsTr("Un PDF por página seleccionada"); visible: operation.currentIndex===1 }
                ComboBox { id: angle; model: ["90°","180°","270°"]; visible: operation.currentIndex===3 }
                CheckBox { id: small; text: qsTr("Reducir tamaño rasterizando: se pierden textos, campos y enlaces"); visible: operation.currentIndex===4 }
                ComboBox { id: language; model: [qsTr("Español e inglés"),qsTr("Español"),qsTr("Inglés")]; visible: operation.currentIndex===8 }
                AppField { id: mark; Layout.fillWidth: true; placeholderText: qsTr("Texto de la marca o anotación"); visible: operation.currentIndex===5||operation.currentIndex===6 }
                AppField { id: officePath; Layout.fillWidth: true; placeholderText: qsTr("LibreOffice: ruta a soffice (vacío = detectar instalación)"); visible: operation.currentIndex===9 }
                Label { text: operation.currentIndex===7?qsTr("Arrastra una zona en la vista previa. Se reconstruirá todo el PDF como imágenes y se eliminará el texto original, adjuntos y capas. No hay forma de recuperar esa zona del resultado; el original se conserva."):operation.currentIndex===10?qsTr("Coloca campos arrastrando sobre la página y añade cada firmante. Se exportan invitaciones HTML, se importan respuestas de consentimiento y se sella una copia final con SHA-256."):qsTr("Fuentes, formularios, anotaciones y firmas previas pueden cambiar. Las operaciones que rasterizan eliminan campos y texto original. Revisa el PDF final antes de compartirlo."); color: Theme.body; font.pixelSize: Theme.caption; Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.Wrap }
                RowLayout { visible: operation.currentIndex===10; Layout.fillWidth: true
                    AppField { id: signer; placeholderText: qsTr("Nombre del firmante"); Layout.fillWidth: true }
                    ActionButton { text: qsTr("Añadir campo"); enabled: signer.text.trim().length>0&&page.selectedId.length>0; onClicked: {let values=page.fields.slice();values.push({page:page.previewPage,rect:page.zone.slice(),signer:signer.text.trim()});page.fields=values} }
                    ActionButton { text: qsTr("Limpiar"); onClicked: page.fields=[] }
                }
                Label { visible: operation.currentIndex===10; text: qsTr("%1 campos preparados").arg(page.fields.length); color: Theme.muted }
                CheckBox { id: accepted; Layout.maximumWidth: editorScroll.availableWidth; text: qsTr("He revisado las advertencias y acepto este uso de bajo riesgo"); checked: false }
                Label { objectName: "pdfBlocker"; visible: text.length>0; text: page.blocker; color: Theme.body; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true; Layout.minimumWidth: 0 }
                ActionButton { objectName: "pdfRun"; text: [qsTr("Unir PDF"),qsTr("Extraer páginas"),qsTr("Reordenar"),qsTr("Girar"),qsTr("Comprimir"),qsTr("Poner marca"),qsTr("Anotar"),qsTr("Eliminar zona"),qsTr("Hacer buscable"),qsTr("Convertir a PDF"),qsTr("Preparar firmas")][operation.currentIndex]||""; variant: "primary"; enabled: page.blocker===""; onClicked: page.request() }
                RowLayout { Layout.fillWidth: true
                    SpinBox { from: 1; to: pdfWorkspace.result.inspection?pdfWorkspace.result.inspection.pageCount:400; value: page.previewPage; onValueModified: page.previewPage=value }
                    ActionButton { text: qsTr("Ver página"); enabled: !pdfWorkspace.busy&&page.selectedId.length>0; onClicked: pdfWorkspace.execute("preview",{document:page.selectedId,page:page.previewPage}) }
                    Label { visible: page.usesZone; text: qsTr("Arrastra para marcar una zona"); color: Theme.muted; font.pixelSize: Theme.caption }
                }
                Item { Layout.fillWidth: true; Layout.preferredHeight: 440; visible: preview.source.toString().length>0; clip: true
                    Image { id: preview; objectName: "pdfPagePreview"; anchors.fill: parent; fillMode: Image.PreserveAspectFit; source: pdfWorkspace.result.preview&&pdfWorkspace.result.document&&pdfWorkspace.result.document.id===page.selectedId?hub.fileUrl(pdfWorkspace.result.preview):""; cache: false; asynchronous: true
                        Rectangle { id: zone; visible: page.usesZone; x: (preview.width-preview.paintedWidth)/2+page.zone[0]*preview.paintedWidth; y: (preview.height-preview.paintedHeight)/2+page.zone[1]*preview.paintedHeight; width: page.zone[2]*preview.paintedWidth; height: page.zone[3]*preview.paintedHeight; color: "#3377cbbb"; border.color: Theme.accent; border.width: 2 }
                        MouseArea { anchors.fill: parent; property real startX: 0; property real startY: 0
                            function point(mouse) {return [Math.max(0,Math.min(1,(mouse.x-(width-preview.paintedWidth)/2)/preview.paintedWidth)),Math.max(0,Math.min(1,(mouse.y-(height-preview.paintedHeight)/2)/preview.paintedHeight))]}
                            onPressed: mouse=>{const p=point(mouse);startX=p[0];startY=p[1]}
                            onPositionChanged: mouse=>{if(pressed){const p=point(mouse);page.zone=[Math.min(startX,p[0]),Math.min(startY,p[1]),Math.max(.001,Math.abs(p[0]-startX)),Math.max(.001,Math.abs(p[1]-startY))]}}
                        }
                    }
                }
                Label { text: pdfWorkspace.result.inspection?pdfWorkspace.result.inspection.warnings.join("\n"):""; textFormat: Text.PlainText; color: Theme.warning; Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.Wrap }
                Label { text: qsTr("Solicitudes de consentimiento"); color: Theme.ink; visible: pdfWorkspace.sessions.length>0 }
                ComboBox { id: session; Layout.fillWidth: true; visible: pdfWorkspace.sessions.length>0; model: pdfWorkspace.sessions; textRole: "id"; onActivated: page.selectedSession=pdfWorkspace.sessions[currentIndex].id }
                RowLayout { visible: pdfWorkspace.sessions.length>0
                    ActionButton { text: qsTr("Importar consentimiento…"); enabled: !pdfWorkspace.busy; onClicked: consent.open() }
                    ActionButton { text: qsTr("Sellar con hash final"); enabled: !pdfWorkspace.busy&&session.currentIndex>=0; onClicked: pdfWorkspace.execute("seal",{session:pdfWorkspace.sessions[session.currentIndex].id}) }
                }
                ActionButton { text: page.advanced?qsTr("Ocultar opciones avanzadas"):qsTr("Opciones avanzadas…"); onClicked: page.advanced=!page.advanced }
                TextArea { objectName: "pdfDocumentPath"; visible: page.advanced&&pdfWorkspace.result.document!==undefined&&pdfWorkspace.result.document.id===page.selectedId&&text.length>0; Layout.fillWidth: true; readOnly: true; selectByMouse: true; text: pdfWorkspace.result.documentPath||""; textFormat: TextEdit.PlainText; wrapMode: TextEdit.WrapAnywhere; color: Theme.muted; background: null }
                RowLayout { visible: page.advanced; Layout.fillWidth: true
                    AppField { id: expiry; Layout.fillWidth: true; placeholderText: qsTr("Caducidad: 2027-01-31T18:00:00-06:00 · vacío = sin caducidad") }
                    ActionButton { text: qsTr("Aplicar"); enabled: !pdfWorkspace.busy&&page.selectedId.length>0; onClicked: pdfWorkspace.execute("expire",{document:page.selectedId,expires:expiry.text}) }
                }
                Label { visible: page.advanced; text: qsTr("Las copias están en: %1\nLa caducidad bloquea el acceso desde aquí; no revoca copias ya guardadas fuera. El borrado sólo retira la copia y conserva el historial.").arg(pdfWorkspace.storePath); textFormat: Text.PlainText; color: Theme.muted; Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.WrapAnywhere; font.pixelSize: Theme.caption }
                TextArea { visible: pdfWorkspace.result.events!==undefined; Layout.fillWidth: true; Layout.preferredHeight: 180; readOnly: true; text: pdfWorkspace.result.events?JSON.stringify(pdfWorkspace.result.events,null,2):""; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; color: Theme.body }
            }
        }
    }
    ProgressBar { Layout.fillWidth: true; visible: pdfWorkspace.busy; value: pdfWorkspace.progress; indeterminate: value===0 }
    Label { text: pdfWorkspace.message; textFormat: Text.PlainText; color: pdfWorkspace.error?Theme.error:Theme.body; Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.Wrap }
    FileDialog { id: inputs; title: qsTr("Documentos para conservar en el almacén"); fileMode: FileDialog.OpenFiles; nameFilters: [qsTr("PDF y Office (*.pdf *.doc *.docx *.odt *.xlsx *.xls *.ods *.ppt *.pptx *.odp)")]; onAccepted: pdfWorkspace.importFiles(selectedFiles) }
    FolderDialog { id: store; title: qsTr("Almacén existente o carpeta vacía"); onAccepted: pdfWorkspace.selectStore(selectedFolder) }
    FolderDialog { id: output; title: qsTr("Exportar copia verificada"); onAccepted: pdfWorkspace.execute("export",{document:page.selectedId,destination:hub.localPath(selectedFolder)}) }
    FolderDialog { id: backup; title: qsTr("Destino del respaldo"); onAccepted: pdfWorkspace.execute("backup",{destination:hub.localPath(selectedFolder)}) }
    FileDialog { id: restoreFile; title: qsTr("Respaldo PDF"); nameFilters: [qsTr("Respaldo ZIP (*.zip)")]; onAccepted: {page.restoreArchive=selectedFile;restoreDestination.open()} }
    FolderDialog { id: restoreDestination; title: qsTr("Crear una carpeta nueva de restauración aquí"); onAccepted: pdfWorkspace.restoreBackup(page.restoreArchive,selectedFolder) }
    FileDialog { id: consent; title: qsTr("Respuesta de consentimiento"); nameFilters: [qsTr("Respuesta JSON (*.json)")]; onAccepted: pdfWorkspace.execute("consent",{response:hub.localPath(selectedFile)}) }
    Dialog { id: remove; width: Math.min(500,Overlay.overlay.width-32); title: qsTr("Borrar esta copia"); modal: true; anchors.centerIn: Overlay.overlay; standardButtons: Dialog.Ok|Dialog.Cancel
        contentItem: Label { wrapMode: Text.Wrap; text: qsTr("Se borrará la copia que guarda el programa. Tu archivo original y el historial se conservan. Las copias que ya guardaste fuera no cambian.") }
        onAccepted: pdfWorkspace.execute("delete",{document:page.selectedId,confirmation:"DELETE"})
    }
}
