import Foundation
import Testing
@testable import DualBootM4

/// La app entera menos los botones: el modelo, el puente y el motor en modo simulación, que no toca ningún disco.
/// `swift test`
@MainActor
@Suite(.serialized)
struct FlujoTests {
    init() throws {
        let raiz = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        setenv("DBM_MOTOR", raiz.appendingPathComponent("motor/motor.py").path, 1)
        setenv("DBM_SIMULAR", "1", 1)
        setenv("DBM_SIMULAR_SEGUNDOS", "0.3", 1)
        unsetenv("DBM_SIMULAR_FALLO")
        unsetenv("DBM_SUDO")
        unsetenv("DBM_SIN_PERMISO")
    }

    private func conSudoDePrueba() {
        let pruebas = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        setenv("DBM_SUDO", pruebas.appendingPathComponent("sudo-de-prueba.sh").path, 1)
    }

    /// Deja el modelo en «Revisar», con una ISO de mentira ya elegida.
    private func listo() async throws -> Modelo {
        let modelo = Modelo()
        #expect(modelo.carga == .cargando && !modelo.macListo && modelo.discoSeleccionado == nil)
        await modelo.cargarEstado()
        #expect(modelo.carga == .lista && modelo.macListo)
        #expect(modelo.discoSeleccionado == nil && modelo.usuarioWindows == "ana")
        let candidato = modelo.estado.discos.first(where: \.apto)
        modelo.serieSeleccionada = try #require(candidato).serie
        let iso = FileManager.default.temporaryDirectory.appendingPathComponent("prueba-\(UUID().uuidString).iso")
        try Data("no es una ISO".utf8).write(to: iso)
        modelo.aceptarArchivoArrastrado(iso)
        try await espera { modelo.iso?.apta == true }
        try FileManager.default.removeItem(at: iso)
        try Data("no es una ISO".utf8).write(to: iso)
        modelo.pantalla = .revisar
        return modelo
    }

    private func espera(_ segundos: Double = 20, _ condicion: () -> Bool) async throws {
        let fin = Date(timeIntervalSinceNow: segundos)
        while !condicion() {
            try #require(Date() < fin, "se acabó el tiempo")
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func limpia(_ modelo: Modelo) {
        if let carpeta = modelo.carpetaTrabajo { try? FileManager.default.removeItem(at: carpeta) }
        if let iso = modelo.rutaISO { try? FileManager.default.removeItem(at: iso) }
    }

    @Test func instalaDePrincipioAFin() async throws {
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: false)
        #expect(modelo.pantalla == .instalando && modelo.trabajando)
        modelo.mostrarDetalles = true
        try await espera { modelo.mostrarClave }
        #expect(!modelo.mostrarDetalles && modelo.puntoSinRetorno && modelo.trabajando)
        #expect(modelo.fases["arranque"] == "hecha" && modelo.fases["terminar"] == "activa")
        modelo.claveMac = "clave de prueba"
        modelo.enviarClave()
        #expect(modelo.claveMac.isEmpty)
        try await espera { modelo.pantalla == .terminar }
        try await espera { !modelo.trabajando }
        #expect(modelo.fases.count == 7 && modelo.fases.values.allSatisfy { $0 == "hecha" })
        #expect(modelo.rutaPerfil.map { FileManager.default.fileExists(atPath: $0.path) } == true)
        #expect(!modelo.registro.contains { $0.contains("clave de prueba") })
    }

    @Test func ensayaSinPasarDelPuntoSinRetorno() async throws {
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: true)
        try await espera { modelo.pantalla == .ensayado }
        #expect(modelo.fases == ["preparar": "hecha", "ensayo": "hecha"] && !modelo.puntoSinRetorno && modelo.rutaPerfil == nil)
    }

    @Test func fallaYReintentaDesdeElMismoTrabajo() async throws {
        setenv("DBM_SIMULAR_FALLO", "drivers", 1)
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: false)
        try await espera { modelo.pantalla == .error }
        try await espera { !modelo.trabajando }
        let carpeta = modelo.carpetaTrabajo
        #expect(modelo.puedeReintentar && modelo.errorCambios == "externo" && modelo.fases["drivers"] == "error")
        modelo.reintentar()
        #expect(modelo.fases["drivers"] == nil && modelo.pantalla == .instalando)
        try await espera { modelo.mostrarClave }
        #expect(modelo.carpetaTrabajo == carpeta)
        modelo.claveMac = "x"
        modelo.enviarClave()
        try await espera { modelo.pantalla == .terminar }
    }

    @Test func cancelarLaClaveDejaReintentar() async throws {
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: false)
        try await espera { modelo.mostrarClave }
        modelo.cancelarClave()
        try await espera { modelo.pantalla == .error }
        #expect(modelo.puedeReintentar && modelo.errorCambios == "interno")
    }

    @Test func cancelaMientrasSePuede() async throws {
        setenv("DBM_SIMULAR_SEGUNDOS", "3", 1)
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: false)
        try await espera { modelo.fases["preparar"] == "activa" }
        modelo.cancelarInstalacion()
        #expect(modelo.cancelando)
        try await espera { modelo.pantalla == .error }
        #expect(modelo.errorTitulo == "Instalación cancelada" && modelo.errorCambios == "ninguno" && !modelo.puedeReintentar)
        try await espera { !modelo.trabajando }
        modelo.empezarDeNuevo()
        #expect(modelo.pantalla == .elegir)
    }

    @Test func respetaCancelarAntesDeQueArranqueElMotor() async throws {
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: false)
        try await espera { modelo.carpetaTrabajo != nil }
        modelo.cancelarInstalacion()
        try await espera { modelo.pantalla == .error }
        #expect(modelo.errorCambios == "ninguno" && !modelo.puntoSinRetorno && modelo.fases["preparar"] != "hecha")
    }

    @Test func unaCancelacionTardiaNoParaElReintento() async throws {
        setenv("DBM_SIMULAR_FALLO", "preparar", 1)
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: true)
        try await espera { modelo.pantalla == .error }
        try await espera { !modelo.trabajando }
        let carpeta = try #require(modelo.carpetaTrabajo)
        FileManager.default.createFile(atPath: carpeta.appendingPathComponent("cancelar").path, contents: Data())
        modelo.reintentar()
        try await espera { modelo.pantalla == .ensayado }
    }

    @Test func pideLaClaveUnaVezYLaUsaTambienAlFinal() async throws {
        conSudoDePrueba()
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.mostrarConfirmacion = true
        modelo.comenzar(ensayo: false)
        #expect(!modelo.mostrarConfirmacion && !modelo.mostrarClave && !modelo.trabajando)
        try await espera { modelo.mostrarClave }
        modelo.enviarClave() // vacía: ni se intenta
        #expect(!modelo.comprobandoClave)
        modelo.claveMac = "otra"
        modelo.enviarClave()
        #expect(modelo.comprobandoClave)
        try await espera { modelo.errorClave != nil }
        #expect(modelo.mostrarClave && modelo.claveMac.isEmpty && !modelo.trabajando && modelo.pantalla == .revisar)
        modelo.claveMac = "clave de prueba"
        modelo.enviarClave()
        try await espera { modelo.trabajando }
        #expect(!modelo.mostrarClave && modelo.pantalla == .instalando)
        var volvioAPedirla = false
        try await espera {
            volvioAPedirla = volvioAPedirla || modelo.mostrarClave
            return modelo.pantalla == .terminar
        }
        #expect(!volvioAPedirla)
        let carpeta = try #require(modelo.carpetaTrabajo)
        for archivo in try FileManager.default.contentsOfDirectory(at: carpeta, includingPropertiesForKeys: [.isRegularFileKey])
        where try archivo.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile == true {
            #expect(!String(decoding: try Data(contentsOf: archivo), as: UTF8.self).contains("clave de prueba"), "\(archivo.lastPathComponent)")
        }
    }

    @Test func cancelarLaClaveDelPrincipioNoEmpiezaNada() async throws {
        conSudoDePrueba()
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: true)
        try await espera { modelo.mostrarClave }
        modelo.claveMac = "a medias"
        modelo.cancelarClave()
        try await Task.sleep(for: .milliseconds(300))
        #expect(!modelo.mostrarClave && modelo.claveMac.isEmpty && !modelo.trabajando && modelo.carpetaTrabajo == nil && modelo.pantalla == .revisar)
    }

    @Test func reintentarVuelveAPedirLaClave() async throws {
        conSudoDePrueba()
        setenv("DBM_SIMULAR_FALLO", "preparar", 1)
        let modelo = try await listo()
        defer { limpia(modelo) }
        modelo.comenzar(ensayo: true)
        try await espera { modelo.mostrarClave }
        modelo.claveMac = "clave de prueba"
        modelo.enviarClave()
        try await espera { modelo.pantalla == .error }
        try await espera { !modelo.trabajando }
        modelo.reintentar()
        try await espera { modelo.mostrarClave }
        #expect(modelo.pantalla == .error && !modelo.trabajando)
        modelo.claveMac = "clave de prueba"
        modelo.enviarClave()
        try await espera { modelo.pantalla == .ensayado }
    }

    @Test func buscarDiscosNoEligeNiSustituyeElDestino() async throws {
        let modelo = Modelo()
        await modelo.cargarEstado()
        #expect(modelo.discoSeleccionado == nil && !modelo.puedeContinuarDisco)
        let candidato = modelo.estado.discos.first(where: \.apto)
        let elegido = try #require(candidato)
        modelo.serieSeleccionada = elegido.serie
        await modelo.cargarEstado()
        #expect(modelo.discoSeleccionado?.serie == elegido.serie && modelo.puedeContinuarDisco)
        modelo.serieSeleccionada = "DESCONECTADO"
        await modelo.cargarEstado()
        #expect(modelo.serieSeleccionada.isEmpty && !modelo.puedeContinuarDisco)
    }

    @Test func sinAccesoTotalNoDejaSeguir() async throws {
        setenv("DBM_SIN_PERMISO", "1", 1)
        let modelo = Modelo()
        await modelo.cargarEstado()
        #expect(modelo.carga == .lista && !modelo.accesoTotal && !modelo.macListo)
        unsetenv("DBM_SIN_PERMISO")
        modelo.miraPermiso() // al volver a la app
        #expect(modelo.accesoTotal && modelo.macListo)
    }

    @Test func rechazaLoQueNoEsUnaISO() async throws {
        let modelo = Modelo()
        modelo.aceptarArchivoArrastrado(URL(fileURLWithPath: "/tmp/foto.png"))
        #expect(modelo.iso == nil && modelo.errorISO != nil)
        modelo.usuarioWindows = "ana maría"
        #expect(!modelo.usuarioValido)
    }

    @Test func diceLosTamañosComoLaCajaDelDisco() {
        #expect(EstadoMotor.demostracion.discos[0].tamaño.replacingOccurrences(of: "\u{a0}", with: " ") == "2 TB")
    }
}
