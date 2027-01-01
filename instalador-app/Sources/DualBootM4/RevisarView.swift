import SwiftUI

struct RevisarView: View {
    @ObservedObject var modelo: Modelo

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Listo para instalar")
                .font(.system(size: 27, weight: .bold))
                .tracking(-0.45)
                .accessibilityAddTraits(.isHeader)

            HStack(spacing: 10) {
                Tarjeta {
                    resumen(icon: "externaldrive.fill", titulo: "Disco externo", detalle: modelo.discoSeleccionado.map { "\($0.modelo) · \($0.tamaño) · \($0.conexion)" } ?? "No hay un disco elegido")
                }
                Tarjeta {
                    resumen(icon: "person.fill", titulo: "Usuario de Windows", detalle: modelo.usuarioWindows)
                }
            }

            Tarjeta {
                HStack(spacing: 11) {
                    MarcaDualBoot(size: 30)
                    VStack(alignment: .leading, spacing: 4) {
                        Text(modelo.iso?.edicion ?? "Windows 11 Pro para ARM")
                            .font(.system(size: 13, weight: .semibold))
                        Text("Build \(modelo.iso?.build ?? "26300.9457") · \(modelo.iso?.idioma ?? "es-MX")")
                            .font(.system(size: 11))
                            .foregroundStyle(.secondary)
                    }
                    Spacer()
                    Label("ISO comprobada", systemImage: "checkmark.circle.fill")
                        .font(.system(size: 10, weight: .medium))
                        .foregroundStyle(.green)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }

            Aviso(icono: "exclamationmark.triangle.fill", titulo: "Se borra todo lo que hay en \(modelo.discoSeleccionado?.modelo ?? "el disco elegido")",
                  detalle: modelo.discoSeleccionado?.contenido == "Windows"
                      ? "Ya hay una partición de Windows. Instalar la borrará junto con tus archivos."
                      : "No se puede deshacer. Contenido actual: \(modelo.discoSeleccionado?.contenido ?? "desconocido").")
            Aviso(icono: "power", titulo: "Cambia el arranque de este Mac",
                  detalle: (modelo.estado.arranque.instalado ? "" : "macOS cede 17 GB. ")
                      + "Al encender, el Mac iniciará Windows (o esperará al portátil, si no tiene 16 GB de memoria). Para entrar en macOS: mantén pulsado el botón de encendido y elige Macintosh HD.",
                  color: Tema.acento)
            Text("Son unos 15 minutos\(modelo.estado.arranque.instalado ? "" : ", más una descarga de 3 GB"). «Probar sin instalar» comprueba el acceso a los discos sin modificar las particiones.")
                .font(.system(size: 11))
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func resumen(icon: String, titulo: String, detalle: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: icon)
                .font(.system(size: 15))
                .foregroundStyle(Tema.acento)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 5) {
                Text(titulo)
                    .font(.system(size: 11, weight: .semibold))
                Text(detalle)
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
