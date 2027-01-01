import SwiftUI

struct TerminarView: View {
    @ObservedObject var modelo: Modelo

    private let pasos = [
        "Pon el SSD en el puerto Thunderbolt 1 (míralo en Información del Sistema). El perfil solo hace falta con un portátil Linux.",
        "Pulsa Apagar y espera 15 segundos. No uses Reiniciar.",
        "Mantén pulsado el botón de encendido hasta que ponga «Cargando opciones de arranque».",
        "Elige AuraJ773G y pulsa Continuar. En la ventana que se abre, escribe ENROLAR y pon tu usuario y tu contraseña del Mac.",
        "Cuando diga LISTO, apaga y enciende normal: con 16 GB de memoria, Windows arranca solo. Con otra memoria, conecta antes el portátil."
    ]

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            VStack(alignment: .leading, spacing: 5) {
                Text(modelo.teniaArranque ? "Preparar el próximo arranque" : "Falta autorizar el arranque")
                    .font(.system(size: 27, weight: .bold))
                    .tracking(-0.45)
                    .accessibilityAddTraits(.isHeader)
                Text(modelo.teniaArranque
                     ? "Windows ya está en el disco. Si ya autorizaste AuraJ773G, basta con apagar y encender."
                     : "Windows ya está en el disco. Para autorizar el arranque hay que apagar el Mac y entrar en las opciones de arranque.")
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
                      detalle: "Entonces sáltate los pasos 3 y 4: apaga y enciende.", color: Tema.acento)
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
            Text("Comprobaciones completadas")
                .font(.system(size: 27, weight: .bold))
                .tracking(-0.45)
                .accessibilityAddTraits(.isHeader)
            Aviso(icono: "checkmark.circle.fill", titulo: "La prueba salió bien",
                  detalle: "La app preparó los archivos, inició la máquina virtual y leyó ambos discos. Las particiones siguen intactas.",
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
