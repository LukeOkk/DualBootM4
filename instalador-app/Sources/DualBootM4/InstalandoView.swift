import SwiftUI

struct InstalandoView: View {
    @ObservedObject var modelo: Modelo

    private var fases: [FaseUI] {
        modelo.ensayo ? [FaseUI(id: "preparar", titulo: "Preparar Windows"), FaseUI(id: "ensayo", titulo: "Comprobar los discos")] : Self.instalacion
    }

    private static let instalacion: [FaseUI] = [
        FaseUI(id: "preparar", titulo: "Preparar Windows"),
        FaseUI(id: "descargar", titulo: "Descargar el arranque"),
        FaseUI(id: "disco", titulo: "Preparar el disco"),
        FaseUI(id: "windows", titulo: "Instalar Windows"),
        FaseUI(id: "drivers", titulo: "Instalar los drivers"),
        FaseUI(id: "arranque", titulo: "Añadir el arranque a este Mac"),
        FaseUI(id: "terminar", titulo: "Elegir el disco de arranque")
    ]

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline) {
                Text(modelo.ensayo ? "Probando sin instalar" : "Instalando Windows")
                    .font(.system(size: 27, weight: .bold))
                    .tracking(-0.45)
                    .accessibilityAddTraits(.isHeader)
                Spacer()
                if modelo.puntoSinRetorno {
                    Chip(texto: "NO DESCONECTAR", color: .orange)
                }
            }

            Tarjeta {
                VStack(alignment: .leading, spacing: 9) {
                    HStack {
                        Text(modelo.textoProgreso)
                            .font(.system(size: 12, weight: .medium))
                        Spacer()
                        if let progress = modelo.progreso {
                            Text("\(Int(progress * 100)) %")
                                .font(.system(size: 11, weight: .semibold, design: .rounded))
                                .monospacedDigit()
                                .foregroundStyle(.secondary)
                        }
                    }
                    if let progress = modelo.progreso {
                        ProgressView(value: progress)
                            .tint(Tema.acento)
                            .accessibilityLabel("Progreso de instalación")
                            .accessibilityValue("\(Int(progress * 100)) por ciento")
                    } else {
                        ProgressView()
                            .progressViewStyle(.linear)
                            .tint(Tema.acento)
                            .accessibilityLabel("Instalación en curso")
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }

            LazyVGrid(columns: [GridItem(.flexible(), alignment: .leading), GridItem(.flexible(), alignment: .leading)], alignment: .leading, spacing: 10) {
                ForEach(fases) { phase in
                    filaFase(phase)
                }
            }
            .padding(.vertical, 1)

            HStack {
                Button {
                    modelo.mostrarDetalles = true
                } label: {
                    Label("Detalles del registro", systemImage: "text.alignleft")
                }
                .buttonStyle(.bordered)
                Spacer()
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func filaFase(_ phase: FaseUI) -> some View {
        let state = modelo.fases[phase.id] ?? "pendiente"
        let symbol: String
        let color: Color
        switch state {
        case "hecha":
            symbol = "checkmark.circle.fill"
            color = .green
        case "omitida":
            symbol = "minus.circle.fill"
            color = .secondary
        case "activa":
            symbol = "arrow.trianglehead.2.clockwise.rotate.90.circle.fill"
            color = Tema.acento
        case "error":
            symbol = "xmark.circle.fill"
            color = .red
        default:
            symbol = "circle"
            color = .secondary.opacity(0.55)
        }
        return HStack(spacing: 8) {
            Image(systemName: symbol)
                .font(.system(size: 14))
                .foregroundStyle(color)
                .accessibilityHidden(true)
            Text(phase.titulo)
                .font(.system(size: 11, weight: state == "activa" ? .semibold : .regular))
                .foregroundStyle(state == "pendiente" ? Color.secondary : Color.primary)
                .lineLimit(1)
            Spacer(minLength: 0)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(phase.titulo): \(state)")
    }
}

struct HojaDetalles: View {
    @ObservedObject var modelo: Modelo
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("Registro de instalación")
                    .font(.system(size: 17, weight: .semibold))
                Spacer()
                Button("Copiar") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(modelo.registro.joined(separator: "\n"), forType: .string)
                }
                .buttonStyle(.bordered)
            }
            ScrollView {
                Text(modelo.registro.isEmpty ? "Todavía no hay detalles." : modelo.registro.joined(separator: "\n"))
                    .font(.system(size: 11, weight: .regular, design: .monospaced))
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(12)
            }
            .background(Color.primary.opacity(0.04), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
            HStack {
                Spacer()
                Button("Cerrar") { dismiss() }
                    .keyboardShortcut(.cancelAction)
            }
        }
        .padding(20)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
