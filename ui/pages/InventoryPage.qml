import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../themes"
import "../components"

ColumnLayout {
    id: page; objectName: "inventoryWorkspace"; spacing: 10
    property var stats: inventory.state.stats || ({})
    function openEntry(){if(entryDialog.record.length>0)fillEntry("",{},"");entryDialog.open()}
    readonly property var entryKeys: ["bra_folio","bra_linea","operacion","pozo","contexto","trinchera","unidad","nivel_std","prof_desde_cm","prof_hasta_cm","caja","bolsa_grande","bolsita","fecha","cantidad_original","comentarios_laboratorio"]
    readonly property var unitKeys: ["sector","parcela","canal","suboperacion","sondeo","punteo","cuadro","estructura","monticulo","basamento","basurero","conchero","fogon","hornilla","cementerio","rasgo_funerario","rasgo_cultural"]
    readonly property var countKeys: ["q_arc","q_arc_coc","q_cer","q_ind","q_lit","q_const","q_muestra","q_vidrio"]
    function fillEntry(record,raw,location){
        entryDialog.record=record
        let show=v=>v===undefined||v===null?"":String(v)
        for(let i=0;i<entryKeys.length;i++)entryFields.itemAt(i).value=show(raw[entryKeys[i]])
        for(let i=0;i<countKeys.length;i++)counts.itemAt(i).value=show(raw[countKeys[i]])
        for(let i=0;i<unitKeys.length;i++)unitFields.itemAt(i).value=show(raw[unitKeys[i]])
        entryDialog.moreUnits=unitKeys.some(k=>show(raw[k]).length>0)
        entryPlace.text=location
    }
    function correct(info){
        detailDialog.close()
        if(info.response){formsDialog.open();formsView.startEdit(info.response,info.form)}
        else{entryDialog.open();fillEntry(info.id,info.raw,info.location)}
    }
    function openCollection(slug){chooserDialog.close();formsDialog.open();formsView.openTemplate(slug)}
    function openChooser(){chooserDialog.open()}
    function openExplorer(code){formsDialog.open();formsView.showExplorer(code||"")}
    function showRecord(id,row){detailDialog.record=id;detailDialog.info=({});detail.text=JSON.stringify(row,null,2);detailDialog.open();inventory.executeForm("forms.record",{record:id})}
    function openForms(){formsDialog.open();inventory.executeForm("forms.open",{})}
    function openNumbers(){numbersDialog.open();numbersView.load()}
    RowLayout { Layout.fillWidth: true
        Symbol { name: "tools"; tint: Theme.accent }
        Label { text: qsTr("Inventario de materiales"); color: Theme.ink; font.pixelSize: Theme.h1; font.weight: Font.DemiBold; Layout.fillWidth: true }
    }
    GlassSurface { Layout.fillWidth: true; implicitHeight: toolbar.implicitHeight+20
        Flow { id: toolbar; anchors.fill: parent; anchors.margins: 10; spacing: 8
            // Sin inventario sólo se puede crear o cargar uno; con él, lo diario queda a la vista y lo ocasional en el menú.
            ActionButton { text: qsTr("Nuevo inventario…"); variant: "primary"; visible: !inventory.opened; enabled: !inventory.busy; onClicked: createDialog.open() }
            ActionButton { text: qsTr("Cargar inventario…"); symbol: "folder"; visible: !inventory.opened; enabled: !inventory.busy; onClicked: openFile.open() }
            ActionButton { text: qsTr("Ingresar material…"); variant: "primary"; visible: inventory.opened; enabled: !inventory.busy; onClicked: page.openChooser() }
            ActionButton { text: qsTr("Localizar y explorar…"); symbol: "search"; visible: inventory.opened; onClicked: page.openExplorer("") }
            ActionButton { text: qsTr("Formularios y QR…"); visible: inventory.opened; enabled: !inventory.busy; onClicked: page.openForms() }
            ActionButton { text: qsTr("N.º de artefacto…"); visible: inventory.opened; enabled: !inventory.busy; onClicked: page.openNumbers() }
            ActionButton { objectName: "inventoryFileMenu"; text: qsTr("Inventario ▾"); visible: inventory.opened; enabled: !inventory.busy; onClicked: fileMenu.open()
                Menu { id: fileMenu; y: parent.height+4; width: 240
                    MenuItem { text: qsTr("Nuevo inventario…"); onTriggered: createDialog.open() }
                    MenuItem { text: qsTr("Cargar inventario…"); onTriggered: openFile.open() }
                    MenuItem { text: qsTr("Importar tabla…"); onTriggered: sourceFile.open() }
                    MenuItem { text: qsTr("Exportar…"); onTriggered: exportFile.open() }
                }
            }
            ActionButton { text: qsTr("Cancelar"); visible: inventory.busy; onClicked: inventory.cancel() }
        }
    }
    Label { text: inventory.databasePath || qsTr("Crea un inventario SQLite o carga uno existente. Importa una copia normalizada del trabajo anterior, después de revisar la vista previa."); textFormat: Text.PlainText; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: Theme.caption; Layout.fillWidth: true }
    Label { visible: inventory.opened; text: qsTr("%1 registros · %2 analizables · %3 excluidos · %4 duplicados · %5 piezas analizables").arg(page.stats.records||0).arg(page.stats.usable||0).arg(page.stats.excluded||0).arg(page.stats.duplicates||0).arg(page.stats.quantity||0); color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
    Label { visible: inventory.opened; text: qsTr("Envases distintos — cajas: %1 · bolsas grandes: %2 · bolsitas: %3. Los conteos de material y de envases se mantienen separados.").arg((inventory.state.containers||{}).box||0).arg((inventory.state.containers||{}).large_bag||0).arg((inventory.state.containers||{}).small_bag||0); color: Theme.muted; wrapMode: Text.Wrap; font.pixelSize: Theme.caption; Layout.fillWidth: true }
    Label { text: inventory.message; textFormat: Text.PlainText; color: inventory.error?Theme.error:Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.caption }
    ProgressBar { visible: inventory.busy; indeterminate: true; Layout.fillWidth: true; Layout.preferredHeight: 4 }
    RowLayout { visible: inventory.opened; Layout.fillWidth: true
        AppField { id: query; placeholderText: qsTr("Buscar contexto, envase, material o registro"); Layout.fillWidth: true; onAccepted: inventory.search(text,onlyPending.checked) }
        CheckBox { id: onlyPending; text: qsTr("Excluidos / pendientes"); font.pixelSize: Theme.caption; onToggled: if(!inventory.busy)inventory.search(query.text,checked) }
        ActionButton { text: qsTr("Buscar"); enabled: !inventory.busy; onClicked: inventory.search(query.text,onlyPending.checked) }
    }
    ListView { Layout.fillWidth: true; Layout.fillHeight: true; clip: true; model: inventory.rows; ScrollBar.vertical: ScrollBar {}
        delegate: ItemDelegate { id: recordRow; required property var modelData; required property int index; width: ListView.view.width; height: Math.max(76,implicitContentHeight+16)
            readonly property var card: (inventory.state.cards||[])[index]||({})
            contentItem: ColumnLayout { spacing: 3
                RowLayout { Layout.fillWidth: true
                    Label { text: recordRow.card.title||recordRow.modelData.registro; textFormat: Text.PlainText; color: Theme.ink; font.weight: Font.DemiBold; Layout.fillWidth: true; elide: Text.ElideRight }
                    Label { text: modelData.cantidad_analisis===null||modelData.cantidad_analisis===undefined?qsTr("Excluido"):Number(modelData.cantidad_analisis)===1?qsTr("1 unidad"):qsTr("%1 unidades").arg(modelData.cantidad_analisis); color: Theme.accent; font.pixelSize: Theme.caption }
                }
                Label { visible: text.length>0; text: recordRow.card.detail||""; textFormat: Text.PlainText; color: Theme.body; font.pixelSize: Theme.caption; Layout.fillWidth: true; elide: Text.ElideRight }
                Label { visible: text.length>0; text: recordRow.card.note||""; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: Theme.caption; Layout.fillWidth: true; elide: Text.ElideRight }
            }
            onClicked: page.showRecord(modelData.registro,modelData)
        }
        Label { anchors.centerIn: parent; visible: parent.count===0; text: inventory.opened?qsTr("Todavía no hay registros que mostrar."):qsTr("Tus materiales, su contexto y su recorrido, en un mismo inventario."); color: Theme.muted; width: parent.width-32; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter }
    }
    RowLayout { visible: inventory.opened; Layout.fillWidth: true
        ActionButton { text: qsTr("Anterior"); enabled: !inventory.busy&&(inventory.state.page||0)>0; onClicked: inventory.search(query.text,onlyPending.checked,inventory.state.page-1) }
        Label { text: qsTr("Página %1 de %2 · %3 resultados").arg((inventory.state.page||0)+1).arg(inventory.state.pages||1).arg(inventory.state.filtered||0); color: Theme.muted; font.pixelSize: Theme.caption; Layout.fillWidth: true }
        ActionButton { text: qsTr("Siguiente"); enabled: !inventory.busy&&(inventory.state.page||0)+1<(inventory.state.pages||1); onClicked: inventory.search(query.text,onlyPending.checked,inventory.state.page+1) }
    }
    Label { text: qsTr("Exporta Inventario, Análisis, Pendientes y Procedencia a Excel, o todos los registros a CSV. La preparación MNCR conserva los tipos de colección separados; la entrega oficial necesita su plantilla digital, sin alterar columnas."); color: Theme.muted; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true }

    Connections { target: inventory; function onCompleted(ok) { if(ok&&inventory.operation==="forms.record")detailDialog.info=inventory.formResult.recordInfo; if(ok&&inventory.operation==="preview"&&Object.keys(inventory.preview).length>0) previewDialog.open(); if(ok&&entryDialog.saving){
        entryDialog.close();entryDialog.saving=false;
        if(entryDialog.record.length>0){fillEntry("",{},"");return}
        entryPlace.text="";
        for(let i=0;i<counts.count;i++)counts.itemAt(i).value="";
        for(let i of [10,12,13])entryFields.itemAt(i).value="";
    } else if(!ok)entryDialog.saving=false } }
    FileDialog { id: openFile; title: qsTr("Cargar inventario"); nameFilters: [qsTr("Inventario ArchaeoHub (*.ahinv)")]; onAccepted: inventory.open(selectedFile) }
    FileDialog { id: newFile; title: qsTr("Guardar nuevo inventario"); fileMode: FileDialog.SaveFile; nameFilters: [qsTr("Inventario ArchaeoHub (*.ahinv)")]; defaultSuffix: "ahinv"; onAccepted: inventory.create(selectedFile,{project:projectName.text,site:siteCode.text}) }
    FileDialog { id: sourceFile; title: qsTr("Revisar fuente normalizada"); nameFilters: [qsTr("Tablas normalizadas (*.json *.xlsx *.csv)")]; onAccepted: inventory.reviewImport(selectedFile) }
    FileDialog { id: exportFile; title: qsTr("Exportar sin reemplazar archivos"); fileMode: FileDialog.SaveFile; nameFilters: [qsTr("Excel (*.xlsx)"),qsTr("CSV (*.csv)")]; defaultSuffix: selectedNameFilter.index===0?"xlsx":"csv"; onAccepted: inventory.exportFile(selectedFile) }
    Dialog { id: formsDialog; title: qsTr("Formularios y etiquetas del inventario"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(1160,page.width); height: Math.min(780,page.height)
        contentItem: InventoryForms { id: formsView; onRecordRequested: (record,row) => page.showRecord(record,row) }
        // Guardar y Cerrar juntos y siempre a la vista. Guardar no cierra: se ingresan fichas una tras otra.
        footer: Item { implicitHeight: formsActions.implicitHeight+24
            RowLayout { id: formsActions; anchors.fill: parent; anchors.margins: 12; spacing: 12
                Item { Layout.fillWidth: true }
                ActionButton { text: qsTr("Cerrar"); onClicked: formsDialog.close() }
                ActionButton { objectName: "inventoryFormSave"; variant: "primary"; visible: formsView.saveShown; enabled: formsView.saveEnabled; text: formsView.saveText; onClicked: formsView.saveAnswers() }
            }
        }
    }
    Dialog { id: numbersDialog; title: qsTr("Número de artefacto del sitio"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(700,page.width); height: Math.min(720,page.height); standardButtons: Dialog.Close
        contentItem: InventoryNumbers { id: numbersView }
    }
    Dialog { id: chooserDialog; objectName: "inventoryChooser"; title: qsTr("¿Qué vas a ingresar?"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(700,page.width); height: Math.min(implicitHeight,page.height); standardButtons: Dialog.Cancel
        contentItem: ScrollView { id: chooserScroll; clip: true; contentWidth: availableWidth
            ColumnLayout { width: chooserScroll.availableWidth; spacing: 8
                Label { text: qsTr("Elige la colección según el manual del MNCR. Cada una abre su propia ficha y se mantiene separada de las demás."); color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
                Repeater {
                    model: [
                        {title: qsTr("Material fragmentario"), hint: qsTr("Anexo 3. Cerámica, lítica, arcilla, vidrio, material constructivo"), slug: "ingreso-material-fragmentario-v1"},
                        {title: qsTr("Artefactos"), hint: qsTr("Anexo 4. Piezas registradas una por una"), slug: "ingreso-artefactos-v1"},
                        {title: qsTr("Restos óseos humanos"), hint: qsTr("Anexo 5. Individuos y partes anatómicas"), slug: "ingreso-restos-humanos-v1"},
                        {title: qsTr("Fauna"), hint: qsTr("Anexo 6. Vertebrados e invertebrados"), slug: "ingreso-fauna-v1"},
                        {title: qsTr("Muestras botánicas"), hint: qsTr("Anexo 7. Semillas, madera y otros restos vegetales"), slug: "ingreso-botanica-v1"},
                        {title: qsTr("Carbón vegetal"), hint: qsTr("Anexo 8. Muestras y radiometría"), slug: "ingreso-carbon-v1"}]
                    delegate: RowLayout { id: option; required property var modelData; Layout.fillWidth: true; spacing: 8
                        ColumnLayout { Layout.fillWidth: true; spacing: 1
                            Label { text: option.modelData.title; color: Theme.ink; font.weight: Font.DemiBold; Layout.fillWidth: true; wrapMode: Text.Wrap }
                            Label { text: option.modelData.hint; color: Theme.muted; font.pixelSize: Theme.caption; Layout.fillWidth: true; wrapMode: Text.Wrap }
                        }
                        ActionButton { visible: option.modelData.slug==="ingreso-material-fragmentario-v1"; text: qsTr("Rápido"); Accessible.name: qsTr("Ingreso rápido de material fragmentario"); enabled: !inventory.busy; onClicked: {chooserDialog.close();page.openEntry()} }
                        ActionButton { text: qsTr("Abrir ficha"); Accessible.name: qsTr("Abrir ficha: %1").arg(option.modelData.title); enabled: !inventory.busy; onClicked: page.openCollection(option.modelData.slug) }
                    }
                }
            }
        }
    }
    Dialog { id: createDialog; title: qsTr("Nuevo inventario"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(500,page.width); standardButtons: Dialog.Ok|Dialog.Cancel
        ColumnLayout { anchors.fill: parent
            Label { text: qsTr("Proyecto"); color: Theme.body }
            AppField { id: projectName; Layout.fillWidth: true }
            Label { text: qsTr("Código del sitio"); color: Theme.body }
            AppField { id: siteCode; Layout.fillWidth: true }
        }
        onAccepted: newFile.open()
    }
    Dialog { id: previewDialog; title: qsTr("Revisar importación"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(660,page.width); standardButtons: Dialog.Cancel
        ColumnLayout { anchors.fill: parent; spacing: 12
            Label { text: inventory.preview.source||""; textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true; color: Theme.muted }
            Label { text: qsTr("%1 registros · %2 analizables · %3 discrepancias · %4 duplicados\nCantidad analizable: %5").arg(inventory.preview.records||0).arg(inventory.preview.usable||0).arg(inventory.preview.pending||0).arg(inventory.preview.duplicates||0).arg(inventory.preview.quantity||0); color: Theme.body; Layout.fillWidth: true; wrapMode: Text.Wrap }
            Label { text: qsTr("Se conservarán los valores originales y el desglose; no se reclasifican descripciones. Si la fuente cambia, debes revisarla otra vez."); wrapMode: Text.Wrap; Layout.fillWidth: true; color: Theme.body }
            Label { visible: inventory.preview.alreadyImported||(inventory.preview.collisions||[]).length>0; text: qsTr("Esta fuente ya se importó o sus identificadores colisionan. No se reemplazarán registros."); color: Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true }
            ActionButton { text: qsTr("Confirmar importación"); variant: "primary"; enabled: !inventory.busy&&!inventory.preview.alreadyImported&&(inventory.preview.collisions||[]).length===0; onClicked: { previewDialog.close();inventory.importReviewed() } }
        }
    }
    Dialog { id: detailDialog; property string record: ""; property var info: ({}); title: qsTr("Registro y trazabilidad"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(760,page.width); height: Math.min(580,page.height); standardButtons: Dialog.Close
        contentItem: ColumnLayout { spacing: 8
            Label { text: detailDialog.info.location?qsTr("Ubicación física: %1").arg(detailDialog.info.location):qsTr("Sin ubicación física registrada"); color: Theme.body; textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Label { visible: !!detailDialog.info.imported; text: qsTr("Este registro viene de una tabla importada; no se corrige aquí para conservar su procedencia."); color: Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Label { visible: !!detailDialog.info.withdrawn; text: qsTr("Situación: %1").arg(detailDialog.info.status||""); color: Theme.warning; wrapMode: Text.Wrap; Layout.fillWidth: true }
            ActionButton { visible: !detailDialog.info.imported&&!detailDialog.info.withdrawn; text: qsTr("Corregir…"); variant: "primary"; enabled: !inventory.busy&&detailDialog.info.id===detailDialog.record; onClicked: page.correct(detailDialog.info) }
            ScrollView { Layout.fillWidth: true; Layout.fillHeight: true; TextArea { id: detail; readOnly: true; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; color: Theme.body; font.pixelSize: Theme.caption } }
        }
    }
    Dialog { id: entryDialog; property bool saving: false; property bool moreUnits: false; property string record: ""; title: record.length>0?qsTr("Corregir material fragmentario"):qsTr("Ingreso de material fragmentario"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.min(760,page.width); height: Math.min(650,page.height); standardButtons: Dialog.Close
        contentItem: ScrollView { clip: true; contentWidth: availableWidth; enabled: !inventory.busy
            ColumnLayout { width: parent.width; spacing: 10
                Label { text: qsTr("Cada ingreso representa un contexto y envase. Cantidad cuenta unidades de material, no bolsitas. No se infieren profundidades."); color: Theme.body; Layout.fillWidth: true; wrapMode: Text.Wrap }
                ActionButton { text: entryDialog.moreUnits?qsTr("Ocultar otras unidades"):qsTr("Otras unidades (Cuadro, Sector, Rasgo…)"); onClicked: entryDialog.moreUnits=!entryDialog.moreUnits }
                GridLayout { columns: 2; Layout.fillWidth: true; visible: entryDialog.moreUnits
                    Repeater { id: unitFields; model: [qsTr("Sector"),qsTr("Parcela"),qsTr("Canal"),qsTr("Suboperación"),qsTr("Sondeo"),qsTr("Punteo"),qsTr("Cuadro"),qsTr("Estructura"),qsTr("Montículo"),qsTr("Basamento"),qsTr("Basurero"),qsTr("Conchero"),qsTr("Fogón"),qsTr("Hornilla-horno"),qsTr("Cementerio"),qsTr("Rasgo funerario"),qsTr("Rasgo cultural")]
                        delegate: ColumnLayout { required property string modelData; Layout.fillWidth: true; property alias value: input.text
                            Label { text: modelData; color: Theme.muted; font.pixelSize: Theme.caption }
                            AppField { id: input; Layout.fillWidth: true; Accessible.name: modelData }
                        }
                    }
                }
                GridLayout { columns: 2; Layout.fillWidth: true
                    Repeater { id: entryFields; model: [qsTr("Bitácora BRA · folio"),qsTr("Bitácora BRA · línea(s)"),qsTr("Operación"),qsTr("Pozo"),qsTr("Contexto"),qsTr("Trinchera"),qsTr("Unidad"),qsTr("Nivel / intervalo"),qsTr("Desde (cm)"),qsTr("Hasta (cm)"),qsTr("Caja"),qsTr("Bolsa grande"),qsTr("Bolsita"),qsTr("Fecha AAAA-MM-DD"),qsTr("Cantidad original"),qsTr("Comentarios")]
                        delegate: ColumnLayout { required property string modelData; Layout.fillWidth: true; property alias value: input.text
                            Label { text: modelData; color: Theme.muted; font.pixelSize: Theme.caption }
                            AppField { id: input; Layout.fillWidth: true; Accessible.name: modelData }
                        }
                    }
                }
                Label { text: qsTr("Desglose explícito por material (vacío = no determinado, 0 = ausencia contada)"); color: Theme.body; Layout.fillWidth: true; wrapMode: Text.Wrap }
                GridLayout { columns: 2; Layout.fillWidth: true
                    Repeater { id: counts; model: [qsTr("Arcilla"),qsTr("Arcilla cocida"),qsTr("Cerámica"),qsTr("Indeterminado"),qsTr("Lítica"),qsTr("Material constructivo"),qsTr("Muestra"),qsTr("Vidrio")]
                        delegate: ColumnLayout { required property string modelData; Layout.fillWidth: true; property alias value: input.text
                            Label { text: modelData; color: Theme.muted; font.pixelSize: Theme.caption }
                            AppField { id: input; Layout.fillWidth: true; Accessible.name: modelData }
                        }
                    }
                }
                Label { text: qsTr("¿Dónde queda guardada la caja? (depósito, estante, posición; si se conoce)"); color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
                AppField { id: entryPlace; Layout.fillWidth: true; Accessible.name: qsTr("Ubicación física de la caja") }
                Label { visible: inventory.error; text: inventory.message; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true }
                ActionButton { text: entryDialog.record.length>0?qsTr("Guardar corrección"):qsTr("Guardar ingreso"); variant: "primary"; enabled: !inventory.busy
                    onClicked: {
                        let row={};
                        for(let i=0;i<page.entryKeys.length;i++)row[page.entryKeys[i]]=entryFields.itemAt(i).value;
                        for(let i=0;i<page.countKeys.length;i++)row[page.countKeys[i]]=counts.itemAt(i).value;
                        for(let i=0;i<page.unitKeys.length;i++)row[page.unitKeys[i]]=unitFields.itemAt(i).value;
                        entryDialog.saving=true;
                        if(entryDialog.record.length>0)inventory.executeForm("forms.updateRecord",{record:entryDialog.record,values:row,location:entryPlace.text})
                        else{if(entryPlace.text.length>0)row.ubicacion_fisica=entryPlace.text;inventory.add(row)}
                    }
                }
            }
        }
    }
}
