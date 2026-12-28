# The Mac app of nx2android

What the native Mac app is and how it is built: a SwiftUI window over `porter`. It takes its functions from the desktop app in `gui/` (PySide6), which stays the one for Windows and Linux, and its shape and look from the Mac app of the sibling project x2arm (a list of games on the left, a card for each step on the right). What this fork added to `porter` is in it too: a checkout's own defaults, the driver choice, saves as one zip, a new engine or driver for an app that is already on the device.

## The shape

```
SwiftUI app  <-- JSON lines over stdin/stdout -->  Python backend  -->  python -m porter port ... --progress json
mac-app/                                           gui/mac/             porter/
(windows, texts)                                   (state, one job, logs)    (does the work)
```

- **The app contains no logic of the port.** Every step is a `porter` command that also works in a terminal. An error can then be repeated without the app, and the two apps cannot drift apart. What a window needs and porter could not do became a porter command first (`porter logs`, `porter devices --details`).
- **A backend process between the two.** Starting Python for each question is too slow for a window that refreshes every two seconds. One backend that lives as long as the window also keeps the job, its output and the log.
- **No web server and no port number.** Pipes need no permission, no free port and no protection against other programs. When the app dies, its end of the pipe closes and the backend notices.

`python -m gui.mac` compiles the app when a source changed and opens it.

A Switch 2 game (a `.nup` file) shows "Switch 2" beside its version. Options its engine does not have are hidden and never sent (`NOT_SWITCH2` in `gui/mac/options.py`); all else is the same.

## What it does

| In the window | porter command | Comes from |
|---|---|---|
| The games in `.gamedump/`, what each folder holds, whether it can be ported | `inspect`, `profiles` | `gui/`, Port and Games |
| Port, install, both with one button; stages, progress, cancel | `port`, `install` | `gui/`, Port |
| Options, starting with the configured defaults | the options of `port` | `gui/`, Port |
| Saves of the game: list, export, copy, import | `saves` | `gui/`, Saves |
| Setup: the check of the tools, their download, the saved paths | `doctor`, `tools`, `config` | `gui/`, Setup |
| The device: name, picture, processor format, free storage | `devices --details` | x2arm |
| Update the engine, change the driver of an app on the device | `host`, `driver` | this fork |
| Icon: search by the name of the game, choose, cut | `port --icon` | x2arm |
| Logs, error report | `logs` | x2arm |

## The protocol

One JSON object per line in each direction. The app numbers its requests and matches the answers by that number.

```
-> {"id": 7, "action": "run", "options": {"game": "HadesII", "steps": ["port", "install"], "serial": "..."}}
<- {"id": 7, "result": null}
<- {"id": 8, "error": "the text of the program", "reason": "keys"}
```

- `run` returns at once. The app asks for `state` every 0.5 s while a job runs and every 2 s otherwise. Polling is simpler than events, and a lost answer repairs itself.
- `state` never waits for a program. Slow answers (inspect, the devices, the doctor) are asked for in the background, and `state` gives the last ones.
- A slow request must not block the progress bar: each request has a thread.
- **Only answers may reach stdout.** The backend replaces `sys.stdout` with `sys.stderr`, so that a stray `print` cannot break the protocol.
- `reason` is a short name (`device`, `storage`, `keys`). The app turns it into a sentence in the user's language that says what to do. Without a known reason it shows the original text.
- The app polls in a task of its own, not in the `.task` of a view, which may end when the window is hidden. While a job runs it holds an activity (`beginActivity`), or macOS slows down an app whose window is covered, and lets the Mac sleep.
- End of stdin means: cancel the job, wait for it, exit.

## Games and files

- The list shows the folders of `.gamedump/` in the main checkout, also when the app was built in a worktree.
- A dropped file or folder gets **hard links** in `.gamedump/<App>/`; nothing is copied, and nothing is written beside the downloads. An update or DLC joins the folder of its game. A file on another volume is refused with the reason: a copy of many GB is the user's decision.
- The app deletes no game file, mod, save or port. Removing one is a matter for the Finder.
- Every port gets `-o <its folder>`.

## Options and defaults

- The defaults are porter's (`config.json` with `porter.local.json` over it). The app keeps only what the user changed for a game and passes only that, so a changed default reaches every game without a choice of its own. The window shows the default beside each option.
- `--settings` replaces the configured pause-menu settings as a whole. The app therefore merges its choice into them.
- Common options are in the window: language, driver, button labels, rumble, on-screen gamepad, menu button, 60 fps, mods. The rest is under "Advanced", the pause menu's Power tab too. An option that is on by default gets a choice (default, on, off), not a switch: a switch only knows "on" and "no choice".
- `--replace-signer` deletes saves. It is no option: the app offers it only after an install failed for that reason, and asks first.

## Jobs, progress and cancelling

- `porter port --progress json` sends `stage`, `step`, `progress`, `stage_end`, `say` and `result`. The app uses these events and never guesses from the text.
- One job at a time, saves and downloads included. Two ports at once share build folders and need much memory.
- Start the command in its own session (`start_new_session=True`) and signal the whole group. Compilers otherwise go on after a cancel.
- Send SIGINT first, SIGTERM after 5 s, SIGKILL after 3 s more. The first one lets porter end cleanly (exit code 130).
- A process started in the background of a shell inherits an ignored SIGINT, and so do its children. The backend resets it: `signal.signal(signal.SIGINT, signal.default_int_handler)`.
- A port is outdated when its files or its options are not those of the last successful build. The backend remembers both at the end of a build; for a port made in a terminal it compares the packed version. It does not know whether a newer engine matters for a game (AGENTS.md says how to decide that).
- Show a bar only when a count is known. Otherwise show the name of the stage and the elapsed time.

## Devices

- Choose the first ready device, and keep the one the user picked as long as it is connected. Every command gets `--device <serial>`. Nothing ever kills the adb server, because other sessions use it.
- Show `unauthorized` and `offline` as states with an explanation ("confirm the message on the device"), not as "no device".
- The ports are arm64: a device without `arm64-v8a` gets a warning and no install button.
- Pictures of known devices: compare the model in lower case without spaces and dashes (`thor`, `odin2mini`, `odin3`), and exclude other models whose name contains one of these. Everything else gets a symbol. Pictures of a manufacturer are copyrighted: they lie in the user's nx2android folder (`devices/<name>.png`), never in the repository, and the app works without them.
- Menus ignore the frame of a picture. Set the size of the `NSImage` itself.
- Installing, updating the engine, changing the driver and exporting or importing a save stop the running game. The window says so before it starts one of the last four.

## Icons by the title

A Switch game has an icon in its control data, and porter uses it. The search is for collections, whose games all carry the collection's icon, and for a user who wants another one; the app never searches by itself.

Order of the sources:

1. SteamGridDB, API v2 with `Authorization: Bearer <key>`, if the user has a key.
2. The wide pictures of the GOG and Steam pages, which mostly show the characters without a logo.
3. Square pictures with a logo and the box art, as a choice.

- Compare titles, never take the first hit. Ignore case, punctuation and ™. A further number or "Demo" is another game.
- `no_logo` is set by users of SteamGridDB and is sometimes wrong. The user sees the icon and can change it.
- For wide pictures, the first proposal is the square with the most differences between neighbouring pixels: that finds the characters.
- One source may fail without failing the search. Download only over https and only from known hosts, also after a redirect.
- The editor has a square that can be moved and scaled, and previews as a circle and a rounded square, large and small.
- The pictures lie in `.gamedump/<App>/icons/`.

The key lies in a file of its own in the user's nx2android folder that only the user can read (mode 600), never in the repository, `porter.local.json`, a URL or a log. A new key is checked with one search before it is saved.

## Logs and error reports

- **One log per start** of the app: versions of all tools, each request with its answer and duration, each error that the user saw.
- **One log per job**: date, commit and changed files, system, tools, device, options of the game, then each command, its full output with times, its duration and its exit code.
- Do not log the polling, or nothing else can be found.
- **"Create an error report"** next to each failure and in the menu. It fetches the logs from the device, packs them with the last jobs into one zip and shows it in the Finder.
- Clean the text when writing and again when packing: the SteamGridDB key, everything in `prod.keys`, title keys, and the home folder. The report contains no game files, no saves and no shaders.
- Reports contain the serial of the device. The app says so: do not attach one to a public issue unread.
- Delete old logs, limit the size of each file in the report, and keep its end: that is where the error is.

They lie in the user's nx2android folder, `mac-app/`.

## Compiling without Xcode

- The command line tools are enough (`xcode-select --install`): `swiftc` compiles all files of `mac-app/` in one call, and `gui/mac/app.py` assembles and signs the bundle (ad hoc).
- **`@State` does not compile there** with the current SDK, because it is a macro and its plugin comes only with Xcode. A type alias avoids it: `typealias Local = SwiftUI.State`, then `@Local private var`. For the same reason `ObservableObject` and `@Published` instead of `@Observable`.
- `Info.plist` holds a hash of the sources, so the app compiles only when one changed. It is built in a temporary folder and renamed at the end.
- Programs started from the Finder have a minimal `PATH`. `Info.plist` holds the path of the Python that compiled the app, and the backend adds the usual folders of Homebrew.
- **macOS asks once before the app, or porter started by it, may read `~/Downloads`** (or the desktop, the documents, another volume), where `prod.keys` often lies. Until the user has answered, the read waits, and every game stays at "Reading the files". `Info.plist` holds a text that says why. The app is signed ad hoc, so macOS can ask again after it was compiled anew. A backend that ends stops its waiting questions.
- Ignore SIGPIPE in the app, or writing to a backend that died ends the app without a message.
- **It is an app for this computer.** For other people's, it must contain Python and be signed and notarized, or macOS refuses it. `packaging/build_bundle.py` stays the bundle for players, with the app in `gui/`.

## The window

- Left: all games with icon, title and state. Right: one game with a card for each step (game files, app, device), one main button that does everything that is missing, then icon, options and saves.
- The main button changes its text with the state ("Port and install", "Install", "Show APK" without a device).
- The window accepts dropped files. An empty window says what can be dropped.
- A text field may not be in the window from the start: macOS gives it the focus and scrolls down to it. "Advanced" is therefore closed whenever a game is opened.
- An error says what happened and what to do, and offers the report. The full output is one click away.
- English and German, by the language of the system.

## Testing

- `tests/test_mac_backend.py` tests the backend with a stand-in for porter: progress, cancel, error reasons, no key in a log, no lost file. No network and no device.
- `python -m gui.mac --test-copy <folder>` makes a copy with its own bundle ID and one more source file (`mac-app/test/`). It reads commands from a file, draws its window with `cacheDisplay(in:to:)` and posts `NSEvent`s to itself, so the window can be checked without the permissions for screen recording and accessibility.
- Start the binary in the copy's `Contents/MacOS/` from a shell: it then has the shell's rights to read folders. With `open` macOS asks for them.
- Limits of this: the list of the sidebar is drawn on its own, and its selected row can be black in the picture. A covered window is not drawn again (`front`). A `DragGesture` of SwiftUI did not react to such events; a small `NSView` with `mouseDown` and `mouseDragged` did. Dropping files from the Finder needs a test by hand.
- An open sheet or file dialog blocks quitting. Make sure that the old test copy has ended before starting the new one, or you look at the old state.
- Give the test copy its own folders (`NX2A_GAMES`, `NX2A_HOME`), so that a test neither overwrites a finished port nor touches a dump.
- The options are remembered by the name of the folder: a test with the same game and the real `NX2A_HOME` changes the options of the real one. Take another folder name, or clean `mac-app/state.json` afterwards.
