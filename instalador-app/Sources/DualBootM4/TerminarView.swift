import SwiftUI

struct TerminarView: View {
    @ObservedObject var modelo: Modelo

    private let pasos = [
        "Guarda el perfil y cópialo al portátil con Linux.",
        "Pulsa Apagar y espera 15 segundos. No uses Reiniciar.",
        "Mantén pulsado el botón de encendido hasta que ponga «Cargando opciones de arranque».",
        "Elige AuraJ773G y pulsa Continuar. En la ventana que se abre, escribe ENROLAR y pon tu usuario y tu contraseña del Mac.",
        "Cuando diga LISTO, apaga. Conecta el portátil por USB y enciende normal: él arranca Windows."
    ]

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            VStack(alignment: .leading, spacing: 5) {
                Text("Falta autorizar el arranque")
                    .font(.system(size: 27, weight: .bold))
                    .tracking(-0.45)
                    .accessibilityAddTraits(.isHeader)
                Text("Windows ya está en el disco. Apple solo deja dar este permiso apagando el Mac y entrando en las opciones de arranque.")
                    .font(.system(size: 13))
                    .foregroundStyle(.secondary)
            }

            VStack(alignment: .leading, spacing: 11) {
                ForEach(Array(pasos.enumerated()), id: \.offset) { indice, texto in
                    HStack(spacing: 12) {
                        Text("\(indice + 1)")
                            .font(.system(size: 12, weight: .bold, design: .rounded))
                            .foregroundStyle(Tema.acento)
                            .frame(width: 25, height: 25)
                            .background(Tema.acento.opacity(0.10), in: Circle())
                        Text(texto)
                            .font(.system(size: 13))
                            .fixedSize(horizontal: false, vertical: true)
                        Spacer(minLength: 0)
                        if indice == 0 {
                            Button("Guardar perfil…") { modelo.guardarPerfil() }
                                .buttonStyle(.bordered)
                        }
                    }
                    .accessibilityElement(children: .contain)
                }
            }

            if modelo.teniaArranque {
                Aviso(icono: "info.circle.fill", titulo: "¿Ya habías escrito ENROLAR en este Mac?",
                      detalle: "Entonces sáltate los pasos 3 y 4: apaga, conecta el portátil y enciende.", color: Tema.acento)
            }
            Aviso(icono: "arrow.uturn.backward", titulo: "Para volver a macOS",
                  detalle: "Mantén pulsado el botón de encendido y elige Macintosh HD.", color: .secondary)
            if let mensaje = modelo.mensajeAccion {
                Text(mensaje)
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}

struct EnsayadoView: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Todo listo para instalar")
                .font(.system(size: 27, weight: .bold))
                .tracking(-0.45)
                .accessibilityAddTraits(.isHeader)
            Aviso(icono: "checkmark.circle.fill", titulo: "La prueba salió bien",
                  detalle: "Windows se preparó, la máquina virtual arranca y tus discos pasan las comprobaciones. No se escribió nada en ningún disco.",
                  color: .green)
            Text("Lo que no se prueba aquí: el borrado, la instalación y el arranque en el Mac.")
                .font(.system(size: 12))
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}

struct ErrorView: View {
    @ObservedObject var modelo: Modelo

    private var cambio: String {
        switch modelo.errorCambios {
        case "externo": "El disco externo ya se borró. Reintentar sigue desde el paso que falló."
        case "interno": "Se añadió el arranque al disco interno; macOS y tus archivos siguen igual. Reintentar sigue desde el paso que falló."
        default: "No se cambió nada en tus discos."
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(modelo.errorTitulo)
                .font(.system(size: 27, weight: .bold))
                .tracking(-0.45)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            if !modelo.errorDetalle.isEmpty {
                ScrollView {
                    Text(modelo.errorDetalle)
                        .font(.system(size: 13))
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                .frame(maxHeight: 150)
                .fixedSize(horizontal: false, vertical: true)
            }
            Aviso(icono: "externaldrive.fill", titulo: "Cómo quedaron tus discos", detalle: cambio,
                  color: modelo.errorCambios == "ninguno" ? .green : .orange)
            HStack(spacing: 10) {
                Button("Ver el registro") { modelo.mostrarDetalles = true }
                    .buttonStyle(.bordered)
                Button("Mostrar en el Finder") { modelo.mostrarRegistroEnFinder() }
                    .buttonStyle(.bordered)
                Text("Lleva el número de serie de tu disco: quítalo antes de compartirlo.")
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}
