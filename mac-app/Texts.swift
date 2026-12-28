import Foundation

private let isGerman = Bundle.main.preferredLocalizations.first?.hasPrefix("de") ?? false
let appLocale = Locale(identifier: isGerman ? "de" : "en")

/// Every text is next to its use, in both languages.
func text(_ english: String, _ german: String) -> String { isGerman ? german : english }

func stepName(_ step: StepKind) -> String {
    switch step {
    case .port: text("Port", "Portieren")
    case .install: text("Install", "Installieren")
    case .export: text("Export the save", "Spielstand sichern")
    case .import: text("Import the save", "Spielstand einspielen")
    case .host: text("Update the engine", "Engine aktualisieren")
    case .driver: text("Change the driver", "Treiber wechseln")
    case .logs: text("Fetch logs", "Protokolle holen")
    case .tools: text("Download the tools", "Werkzeuge laden")
    }
}

/// The stages of porter have English names, some with a version behind them.
func stageName(_ name: String) -> String {
    let known: [(String, String, String)] = [
        ("build nx_extract", "Prepare the unpacker", "Entpacker vorbereiten"),
        ("pack DLC", "Pack the DLC", "DLC packen"),
        ("extract DLC", "Unpack the DLC", "DLC entpacken"),
        ("extract system data", "Unpack system data", "Systemdaten entpacken"),
        ("extract", "Unpack the game", "Spiel entpacken"),
        ("decompress NSZ / XCZ", "Decompress the game files", "Spieldateien dekomprimieren"),
        ("rewrite", "Rewrite the code of the game", "Code des Spiels umschreiben"),
        ("patch", "Rewrite the code of the game", "Code des Spiels umschreiben"),
        ("shader split", "Read the shaders", "Shader auslesen"),
        ("Vulkan shaders", "Translate the shaders", "Shader übersetzen"),
        ("host", "Compile the engine", "Engine kompilieren"),
        ("APK", "Build the app", "App bauen"),
        ("data pack", "Pack the game data", "Spieldaten packen"),
        ("mods", "Add the mods", "Mods einbauen"),
        ("60 fps", "Set up 60 fps", "60 fps einrichten"),
        ("GLSLC capture", "Capture shaders on the device", "Shader auf dem Gerät erfassen"),
        ("install", "Install on the device", "Auf dem Gerät installieren"),
    ]
    guard let hit = known.first(where: { name == $0.0 || name.hasPrefix($0.0 + " ") }) else { return name }
    let rest = name.dropFirst(hit.0.count).trimmingCharacters(in: .whitespaces)
    return text(hit.1, hit.2) + (rest.isEmpty ? "" : " (\(rest))")
}

func duration(_ seconds: Double) -> String {
    let s = Int(seconds.rounded())
    return s < 60 ? "\(s) s" : s < 3600 ? String(format: "%d:%02d min", s / 60, s % 60) : String(format: "%d:%02d h", s / 3600, s / 60 % 60)
}

func fileSize(_ bytes: Int64) -> String { bytes.formatted(.byteCount(style: .file).locale(appLocale)) }

func languageName(_ code: String) -> String {
    switch code {
    case "": text("English", "Englisch")
    case "system": text("As the device", "Wie das Gerät")
    default: appLocale.localizedString(forIdentifier: code) ?? code
    }
}

func statusName(_ status: String) -> String {
    switch status {
    case "playable": text("Playable", "Spielbar")
    case "wip": text("Playable, parts missing", "Spielbar, Teile fehlen")
    case "boots": text("Only starts", "Startet nur")
    case "experimental", "": text("Experimental", "Experimentell")
    default: status
    }
}

/// Say in plain words what a known error means and what to do.
func explanation(of reason: String?) -> String? {
    guard let reason else { return nil }
    switch reason {
    case "keys":
        return text("prod.keys is missing or cannot be used. Choose the file that you dumped from your own Switch in the settings.",
                    "prod.keys fehlt oder ist nicht brauchbar. Wähle in den Einstellungen die Datei, die du von deiner eigenen Switch ausgelesen hast.")
    case "tools":
        return text("A tool is missing. The settings show which one, and can download it.",
                    "Ein Werkzeug fehlt. Die Einstellungen zeigen, welches, und können es laden.")
    case "device":
        return text("The device is not connected. Connect it, turn on USB debugging and choose it at the top.",
                    "Das Gerät ist nicht verbunden. Schließe es an, schalte USB-Debugging ein und wähle es oben aus.")
    case "unauthorized":
        return text("Confirm the message about USB debugging on the device.", "Bestätige auf dem Gerät die Frage nach dem USB-Debugging.")
    case "processor":
        return text("This device cannot run the ports: they need a 64-bit ARM processor and a 64-bit Android.",
                    "Dieses Gerät kann die Portierungen nicht ausführen: Sie brauchen einen 64-Bit-ARM-Prozessor und ein 64-Bit-Android.")
    case "textures":
        return text("The graphics chip of the device cannot read the textures of this game.", "Der Grafikchip des Geräts kann die Texturen dieses Spiels nicht lesen.")
    case "storage":
        return text("Your Mac has too little free space. A port needs about twice the size of the game files.",
                    "Auf deinem Mac ist zu wenig Platz frei. Eine Portierung braucht etwa das Doppelte der Spieldateien.")
    case "device_storage":
        return text("The device has too little free space.", "Auf dem Gerät ist zu wenig Platz frei.")
    case "signature":
        return text("The app on the device was made on another computer, so it cannot be updated. It has to be uninstalled first, and its save goes with it. Export the save in the pause menu of the game before.",
                    "Die App auf dem Gerät wurde auf einem anderen Computer gebaut und lässt sich nicht aktualisieren. Sie muss zuerst deinstalliert werden, und ihr Spielstand geht dabei verloren. Sichere ihn vorher im Pausenmenü des Spiels.")
    case "downgrade":
        return text("A newer version of the app is on the device. Raise the version offset under Advanced, port again, and the save stays.",
                    "Auf dem Gerät ist eine neuere Version der App. Erhöhe unter „Erweitert“ den Versionszuschlag und portiere noch einmal, dann bleibt der Spielstand erhalten.")
    case "old_app":
        return text("The app on the device is too old for this. Port the game again and install it; the save stays.",
                    "Die App auf dem Gerät ist dafür zu alt. Portiere das Spiel noch einmal und installiere es, der Spielstand bleibt erhalten.")
    case "no_save":
        return text("There is no save yet. Save in the game once.", "Es gibt noch keinen Spielstand. Speichere im Spiel einmal.")
    case "no_logs":
        return text("There are no logs yet. Start the game on the device once.", "Es gibt noch keine Protokolle. Starte das Spiel einmal auf dem Gerät.")
    case "no_port":
        return text("Port the game first.", "Portiere das Spiel zuerst.")
    case "no_game":
        return text("The folder of this game is no longer there.", "Der Ordner dieses Spiels ist nicht mehr da.")
    case "no_dump":
        return text("There is no game in it. nx2android reads NSP, NSZ, XCI, XCZ and NUP files.", "Darin ist kein Spiel. nx2android liest NSP-, NSZ-, XCI-, XCZ- und NUP-Dateien.")
    case "no_base":
        return text("The game itself is missing: this is only an update or DLC. Add the file of the base game too.",
                    "Das Spiel selbst fehlt: Das ist nur ein Update oder DLC. Füge auch die Datei des Grundspiels hinzu.")
    case "needs_nup":
        return text("This is a Switch 2 game. nx2android reads those only as a NUP file (.nup); its DLC may lie beside it as NSP.",
                    "Das ist ein Switch-2-Spiel. nx2android liest solche nur als NUP-Datei (.nup), DLC darf als NSP daneben liegen.")
    case "no_title":
        return text("The files do not say which game they are. Set prod.keys in the settings, or write the title ID into the file name, like [0100…].",
                    "Den Dateien ist nicht anzusehen, welches Spiel sie enthalten. Stelle prod.keys in den Einstellungen ein oder schreibe die Title-ID in den Dateinamen, etwa [0100…].")
    case "several_games":
        return text("These are files of several games. Add one game at a time.", "Das sind Dateien mehrerer Spiele. Füge ein Spiel nach dem anderen hinzu.")
    case "file_exists":
        return text("The game already has another file with this name.", "Das Spiel hat schon eine andere Datei mit diesem Namen.")
    case "other_volume":
        return text("The file is on another drive than the games folder. nx2android does not copy big files by itself: copy it to this Mac first, then add it.",
                    "Die Datei liegt auf einem anderen Laufwerk als der Spieleordner. nx2android kopiert große Dateien nicht von selbst: Kopiere sie erst auf diesen Mac und füge sie dann hinzu.")
    case "unsupported":
        return text("There is no profile for this game yet. You can still try it, but it may not start.",
                    "Für dieses Spiel gibt es noch kein Profil. Du kannst es trotzdem versuchen, vielleicht startet es aber nicht.")
    case "damaged":
        return text("A game file is damaged or incomplete.", "Eine Spieldatei ist beschädigt oder unvollständig.")
    case "mod":
        return text("A mod cannot be built in.", "Eine Mod lässt sich nicht einbauen.")
    case "driver":
        return text("This is no usable driver. Choose a .so library or the folder with its meta.json.",
                    "Das ist kein brauchbarer Treiber. Wähle eine .so-Bibliothek oder den Ordner mit ihrer meta.json.")
    case "picture":
        return text("This picture cannot be used.", "Dieses Bild lässt sich nicht verwenden.")
    case "exists":
        return text("A file with this name is already in the folder. Choose another one.", "Im Ordner liegt schon eine Datei mit diesem Namen. Wähle einen anderen.")
    case "offline":
        return text("The search for pictures does not answer. Check the internet connection.", "Die Bildersuche antwortet nicht. Prüfe die Internetverbindung.")
    case "key":
        return text("SteamGridDB does not accept this key.", "SteamGridDB nimmt diesen Schlüssel nicht an.")
    case "busy":
        return text("Something else is still running. Wait for it or cancel it.", "Es läuft noch etwas anderes. Warte darauf oder brich es ab.")
    case "moved":
        return text("The folder of nx2android was moved. Run `python -m gui.mac` there once.", "Der Ordner von nx2android wurde verschoben. Führe dort einmal `python -m gui.mac` aus.")
    case "python":
        return text("The Python that built this app is gone. Run `python -m gui.mac` in the folder of nx2android once.",
                    "Das Python, mit dem diese App gebaut wurde, fehlt. Führe im Ordner von nx2android einmal `python -m gui.mac` aus.")
    case "backend":
        return text("The connection to nx2android's program broke. Start the app again. Details are in \(Backend.errors.path).",
                    "Die Verbindung zum Programm von nx2android ist abgebrochen. Starte die App neu. Details stehen in \(Backend.errors.path).")
    default:
        return nil
    }
}
