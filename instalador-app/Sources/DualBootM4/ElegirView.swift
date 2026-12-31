import SwiftUI
import UniformTypeIdentifiers

struct ElegirView: View {
    @ObservedObject var modelo: Modelo

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            Text(modelo.estado.mac.compatible ? "¿Qué quieres instalar?" : "Este Mac no es compatible")
                .font(.system(size: 27, weight: .bold))
                .tracking(-0.45)
                .accessibilityAddTraits(.isHeader)
            if modelo.estado.mac.compatible {
                tarjetaWindows
                    .frame(minHeight: 200, maxHeight: 267)
                selectorISO
            }
            avisos
            if let message = modelo.mensajeAccion {
                Text(message)
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
                    .lineLimit(2)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    /// Lo que impide seguir, de lo primero que hay que arreglar a lo último. Solo se enseña uno a la vez.
    @ViewBuilder
    private var avisos: some View {
        if Motor.enSitioProvisional {
            Aviso(icono: "folder.fill", titulo: "Mueve la app a Aplicaciones",
                  detalle: "macOS la está ejecutando desde una copia temporal. Ciérrala, arrástrala a Aplicaciones y ábrela desde allí.")
        } else if modelo.carga == .cargando {
            HStack(spacing: 9) {
                ProgressView().controlSize(.small)
                Text("Revisando este Mac…")
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
            }
        } else if modelo.carga == .sinPython {
            Aviso(icono: "wrench.and.screwdriver.fill", titulo: "Faltan las herramientas de Apple",
                  detalle: "La app usa el Python que viene con ellas. Se instalan una vez, desde Apple.") {
                Button("Instalar…") { modelo.instalarPython() }.buttonStyle(.bordered)
                comprobar
            }
        } else if case .fallo(let motivo) = modelo.carga {
            Aviso(icono: "exclamationmark.triangle.fill", titulo: "No se pudo empezar", detalle: motivo, color: .red) { comprobar }
        } else if !modelo.estado.mac.compatible {
            Aviso(icono: "exclamationmark.triangle.fill", titulo: "Solo para el Mac mini M4",
                  detalle: modelo.estado.mac.motivo ?? "Esta versión no sirve para otro modelo.")
        } else if !modelo.estado.usuario.admin {
            Aviso(icono: "person.fill.xmark", titulo: "Hace falta un usuario administrador",
                  detalle: "Entra en macOS con una cuenta de administrador y abre la app desde ella.")
        } else if !modelo.accesoTotal {
            Aviso(icono: "lock.fill", titulo: "Falta un permiso de macOS",
                  detalle: "Activa DualBootM4 en «Acceso total al disco» y vuelve a abrir la app. Sin eso, macOS no deja leer ni escribir "
                      + "los discos. Si no sale en la lista, añádela con +.") {
                Button("Abrir Ajustes") { modelo.abrirAccesoTotal() }.buttonStyle(.bordered)
            }
        } else if !modelo.estado.herramientas.faltan.isEmpty {
            Aviso(icono: "wrench.and.screwdriver.fill", titulo: "Faltan herramientas",
                  detalle: modelo.estado.herramientas.brew
                      ? modelo.estado.herramientas.faltan.joined(separator: ", ")
                      : "Instala Homebrew y después " + modelo.estado.herramientas.faltan.joined(separator: ", ") + ".") {
                if modelo.estado.herramientas.brew {
                    Button("Instalar con Homebrew") { modelo.instalarHerramientas() }.buttonStyle(.bordered)
                } else {
                    Button("Ir a brew.sh") { modelo.abrirHomebrew() }.buttonStyle(.bordered)
                }
                comprobar
            }
        } else if let aviso = modelo.estado.aviso {
            Aviso(icono: "calendar.badge.exclamationmark", titulo: "Certificado caducado", detalle: aviso)
        }
    }

    private var comprobar: some View {
        BotonConsultar(modelo: modelo, titulo: "Comprobar otra vez")
    }

    private var tarjetaWindows: some View {
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 13) {
                HStack(spacing: 11) {
                    MarcaDualBoot(size: 40)
                    Text("Windows 11")
                        .font(.system(size: 21, weight: .bold))
                    Chip(texto: "BETA")
                }
                Text("Windows 11 Pro para ARM, nativo en tu Mac mini M4, con los drivers del proyecto.")
                    .font(.system(size: 13))
                    .foregroundStyle(.primary.opacity(0.78))
                    .fixedSize(horizontal: false, vertical: true)
                Text("Para arrancarlo hace falta, cada vez, un portátil con Linux conectado por USB, que se prepara aparte. La aceleración 3D (Direct3D 11 y 12) es experimental y la enciende ese portátil.")
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 2)
                HStack(spacing: 6) {
                    Image(systemName: "checkmark.circle.fill")
                        .foregroundStyle(Tema.acento)
                    Text("Seleccionado")
                        .font(.system(size: 11, weight: .medium))
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 19)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
            EscritorioPreview()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .padding(17)
                .background(Tema.acento.opacity(0.13))
        }
        .background(Color.primary.opacity(0.025), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay {
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .strokeBorder(Tema.acento, lineWidth: 1.5)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Windows 11, seleccionado. Windows 11 Pro para ARM, nativo en tu Mac mini M4, con los drivers del proyecto. Para arrancarlo hace falta, cada vez, un portátil con Linux conectado por USB, que se prepara aparte. La aceleración 3D (Direct3D 11 y 12) es experimental y la enciende ese portátil.")
    }

    private var selectorISO: some View {
        HStack(alignment: .center, spacing: 12) {
            VStack(alignment: .leading, spacing: 3) {
                Text("ISO de Windows")
                    .font(.system(size: 13, weight: .semibold))
                Text("Windows 11 ARM64, build 26300.9457. La consigues tú.")
                    .font(.system(size: 10.5))
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 4)
            Button("Elegir ISO…") { modelo.elegirISO() }
                .buttonStyle(.bordered)
                .accessibilityHint("Abre un selector que solo acepta archivos ISO")
            VStack(alignment: .leading, spacing: 3) {
                if let url = modelo.rutaISO {
                    Text(url.lastPathComponent)
                        .font(.system(size: 11, weight: .medium))
                        .lineLimit(1)
                    if let iso = modelo.iso, iso.apta {
                        Label("Build \(iso.build ?? "desconocida") · \(iso.idioma ?? "idioma sin indicar")", systemImage: "checkmark.circle.fill")
                            .font(.system(size: 10))
                            .foregroundStyle(.green)
                            .lineLimit(1)
                    } else {
                        Text(modelo.errorISO ?? "Comprobando la ISO…")
                            .font(.system(size: 10))
                            .foregroundStyle(modelo.errorISO == nil ? Color.secondary : Color.red)
                            .lineLimit(2)
                    }
                } else {
                    Text("Ningún archivo elegido")
                        .font(.system(size: 11))
                        .foregroundStyle(.secondary)
                }
            }
            .frame(maxWidth: 205, alignment: .leading)
            .accessibilityElement(children: .combine)
        }
        .padding(.horizontal, 2)
        .padding(.vertical, 2)
        .onDrop(of: [UTType.fileURL], isTargeted: nil) { providers in
            guard let provider = providers.first else { return false }
            provider.loadItem(forTypeIdentifier: UTType.fileURL.identifier, options: nil) { item, _ in
                let url: URL?
                if let value = item as? URL {
                    url = value
                } else if let data = item as? Data {
                    url = URL(dataRepresentation: data, relativeTo: nil)
                } else {
                    url = nil
                }
                if let url {
                    Task { @MainActor in modelo.aceptarArchivoArrastrado(url) }
                }
            }
            return true
        }
    }
}
