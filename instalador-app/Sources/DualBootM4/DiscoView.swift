import SwiftUI

struct DiscoView: View {
    @ObservedObject var modelo: Modelo

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            HStack(alignment: .firstTextBaseline) {
                Text("¿Dónde lo instalamos?")
                    .font(.system(size: 27, weight: .bold))
                    .tracking(-0.45)
                    .accessibilityAddTraits(.isHeader)
                Spacer()
                if !modelo.estado.discos.isEmpty {
                    BotonConsultar(modelo: modelo, titulo: "Buscar otra vez")
                        .controlSize(.small)
                }
            }

            if modelo.estado.discos.isEmpty {
                sinDiscos
            } else {
                ScrollView(.vertical) {
                    VStack(spacing: 8) {
                        ForEach(modelo.estado.discos) { disco in
                            Button {
                                modelo.serieSeleccionada = disco.serie
                            } label: {
                                filaDisco(disco)
                            }
                            .buttonStyle(.plain)
                            .disabled(!disco.apto)
                            .opacity(disco.apto ? 1 : 0.85)
                        }
                    }
                    .padding(.vertical, 1)
                }
                .frame(maxHeight: 206)
                .fixedSize(horizontal: false, vertical: true)

                HStack(spacing: 14) {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("Usuario de Windows")
                            .font(.system(size: 12, weight: .semibold))
                        TextField("usuario", text: $modelo.usuarioWindows)
                            .textFieldStyle(.roundedBorder)
                            .frame(width: 220)
                            .accessibilityLabel("Usuario de Windows")
                    }
                    Text(modelo.usuarioValido
                         ? "La cuenta se crea sin contraseña: ponle una desde Windows."
                         : "Hasta 20 letras sin tilde, números o guiones, sin espacios.")
                        .font(.system(size: 11))
                        .foregroundStyle(modelo.usuarioValido ? Color.secondary : Color.red)
                        .padding(.top, 19)
                    Spacer(minLength: 0)
                }

                Tarjeta {
                    HStack(spacing: 11) {
                        Image(systemName: "internaldrive.fill")
                            .font(.system(size: 17))
                            .foregroundStyle(Tema.acento)
                            .accessibilityHidden(true)
                        VStack(alignment: .leading, spacing: 4) {
                            Text("En este Mac")
                                .font(.system(size: 12, weight: .semibold))
                            Text(modelo.estado.arranque.instalado
                                 ? "El arranque ya está instalado: se reutiliza."
                                 : "macOS cede 17 GB del disco interno para el arranque de Windows. Tus archivos no se tocan.")
                                .font(.system(size: 11))
                                .foregroundStyle(.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        Spacer(minLength: 0)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }

                if !modelo.hayEspacio {
                    Aviso(icono: "internaldrive", titulo: "Falta espacio en este Mac",
                          detalle: "Quedan \(Int(modelo.estado.espacio.libre_gb)) GB libres y hacen falta \(Int(modelo.estado.espacio.necesario_gb)) mientras instala.") {
                        BotonConsultar(modelo: modelo, titulo: "Comprobar otra vez")
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func filaDisco(_ disco: DiscoInfo) -> some View {
        let selected = modelo.serieSeleccionada == disco.serie
        return HStack(spacing: 12) {
            Image(systemName: selected ? "checkmark.circle.fill" : "externaldrive.fill")
                .font(.system(size: 19))
                .foregroundStyle(selected ? Tema.acento : Color.secondary)
                .frame(width: 25)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                HStack(spacing: 7) {
                    Text(disco.modelo)
                        .font(.system(size: 13, weight: .semibold))
                    Text(disco.tamaño)
                        .font(.system(size: 11, weight: .medium))
                        .foregroundStyle(.secondary)
                    if selected { Chip(texto: "SELECCIONADO") }
                }
                Text("\(disco.conexion) · \(disco.contenido)")
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                if let reason = disco.motivo, !disco.apto {
                    Text(reason)
                        .font(.system(size: 10))
                        .foregroundStyle(.secondary)
                        .lineLimit(2)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 13)
        .padding(.vertical, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(selected ? 0.045 : 0.025), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay {
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .strokeBorder(selected ? Tema.acento : Color.primary.opacity(0.10), lineWidth: selected ? 1.4 : 1)
        }
        .contentShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        .accessibilityLabel("\(disco.modelo), \(disco.tamaño), \(disco.conexion), \(disco.contenido)\(disco.apto ? (selected ? ", seleccionado" : "") : ", no apto: \(disco.motivo ?? "")")")
    }

    private var sinDiscos: some View {
        VStack(alignment: .leading, spacing: 14) {
            Tarjeta {
                VStack(alignment: .leading, spacing: 11) {
                    Label("No se encontraron discos externos", systemImage: "externaldrive.badge.exclamationmark")
                        .font(.system(size: 14, weight: .semibold))
                    Text("Conecta un SSD NVMe en una caja Thunderbolt o USB4 y pulsa Buscar otra vez.")
                        .font(.system(size: 12))
                        .foregroundStyle(.secondary)
                    BotonConsultar(modelo: modelo, titulo: "Buscar otra vez")
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }
}
