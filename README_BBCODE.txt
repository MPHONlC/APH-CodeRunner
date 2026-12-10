[SIZE="5"][COLOR="SeaGreen"]APH-CodeRunner[/COLOR][/SIZE]
[COLOR="Gray"][i]An in-game Lua code editor and runner.[/i][/COLOR]

[SIZE="3"][COLOR="DarkOrchid"]Dependencies:[/COLOR][/SIZE]

This addon requires:
[LIST]
[*] [url="https://www.esoui.com/downloads/info4917-LibAPH.html"][COLOR="#FF69B4"]LibAPH[/COLOR][/url] [COLOR="Gray"][i](Required Unified helpers shared with my addons)[/i][/COLOR]
[/LIST]
[b]LibCompression[/b] is optional. With it installed, tick [b]Compression[/b] in the editor to pack your saved code, and pick [b]LZSS[/b] or [b]LZW[/b] in the box next to it.

[SIZE="3"][COLOR="DarkOrchid"]Features[/COLOR][/SIZE]

[LIST]
[*] [b]Long slash commands:[/b] paste [color=#00FFFF]/script[/color] or [color=#00FFFF]/run[/color] lines as they are, past the chat box limit. The slash part is dropped and the rest runs as Lua.
[*] [b]Saved snippets:[/b] every box is saved per account and server, so a command you use each session is there after login. Tick the boxes you want and press [b]Run All[/b].
[*] [b]Profiles:[/b] separate sets of boxes, with New, Copy, rename and Delete.
[*] [b]Whole add-ons:[/b] one box per .lua file in manifest order, each with its own add-on name and SavedVariables names. [b]Run All[/b] loads them in order, then sends EVENT_ADD_ON_LOADED and EVENT_PLAYER_ACTIVATED; files with different add-on names get a run each. A box of plain [i]/script[/i] lines doesn't need names, so both name boxes grey out until its code uses EVENT_ADD_ON_LOADED.
[*] [b]Sandbox:[/b] globals, events, update loops, delayed calls, callbacks, slash commands and windows a run creates are tracked, and its hooks go quiet once it stops. [b]Stop[/b] ends the last run, [b]Terminate All[/b] ends every run, and both reload the UI.
[*] [b]Throwaway SavedVariables:[/b] ZO_SavedVars calls and the SavedVariables names you type get tables of their own, and the [b]SavedVars[/b] window shows them as they change, with search.
[*] [b]Errors:[/b] the [b]Errors[/b] window collects them with a count on its button, and a failed run jumps to the failing line. Untick [b]Chat Logs[/b] to keep them out of chat. [b]Errors[/b], [b]Problems[/b] and [b]Debug[/b] open under the [b]SavedVars[/b] window, or beside the editor and follow it when it moves; when more than one is open they share one spot, and the button in the title bar swaps them.
[*] [b]Live checks:[/b] tick [b]Live checks[/b] in the [b]Problems[/b] window and your boxes are checked as you type, with my custom rule ids and advice from esoui best practices. Line numbers turn red, amber or blue; hover one to read it, or click a row in [b]Problems[/b] to go to its line. Off by default.
[LIST]
[*] Lua syntax errors
[*] Global variable and function pollution
[*] Defensive [color=#00FFFF]pcall[/color] that might hide errors
[*] Existence checks on documented game globals
[*] A local alias that exists while the global is still used
[*] High-frequency events registered without [color=#00FFFF]AddFilterForEvent[/color]
[*] Calls to functions that exist nowhere
[*] Leftover debug output
[*] Globals read as nil while your code runs
[/LIST]
[*] [b]Debug:[/b] three tabs. [b]Output[/b] lists what [color=#00FFFF]d()[/color] and [color=#00FFFF]df()[/color] print from your runs, up to 500 lines, with each run's start; untick [b]Also in chat[/b] to keep chat quiet. [b]Watch[/b] reads names or expressions you add, such as [color=#00FFFF]MyAddon.settings[/color] or [color=#00FFFF]#MyAddon.list[/color], every second from the newest run, and they stay for next time. [b]Stack[/b] shows the call stack of each error, the failing line first; click a line from your boxes to go to it, and [b]Older[/b] and [b]Newer[/b] step through the errors.
[*] [b]Editor:[/b] line numbers, Undo and Redo per box, search with Enter and Shift+Enter, font size, and suggestions from the game's names and the open file as you type. Tab or a click takes one.
[*] [b]Show in menus:[/b] keeps the editor open while menus are up.
[/LIST]

[SIZE="3"][COLOR="DarkOrchid"]Why use it?[/COLOR][/SIZE]

A text editor and [color=#00FFFF]/reloadui[/color] still work, and for a finished add-on that's the way to go. CodeRunner covers the steps in between:
[LIST]
[*] Run a long [color=#00FFFF]/script[/color] you use every session without typing it again.
[*] Try an API call or a fix and see the result without modifying your local copy.
[*] Load an add-on's files from a forum post or a bug report and see where it errors, without installing it.
[*] Test against throwaway SavedVariables so your own saved data stays as it was.
[/LIST]

[SIZE="3"][COLOR="DarkOrchid"]Demos[/COLOR][/SIZE]

[b]PC[/b]
[SPOILER]
[b]Demo window[/b]
[IMG]https://i.postimg.cc/XJ06YMhg/APH-CODERUNNER-DEMOWINDOW.gif[/IMG]

[b]ALC inside CodeRunner[/b]
[IMG]https://i.postimg.cc/3Rg7Xrm3/APH-CODERUNNER-ALC-INSIDE-CODERUNNER.gif[/IMG]

[b]ALC SavedVariables inside CodeRunner[/b]
[IMG]https://i.postimg.cc/28HYFKbY/APH-CODERUNNER-ALC-SAVEDVARIABLES-INSIDE-CODERUNNER.gif[/IMG]

[b]ALC error inside CodeRunner[/b]
[IMG]https://i.postimg.cc/wjv6Cp8q/APH-CODERUNNER-ALC-ERROR-INSIDE-CODERUNNER.gif[/IMG]
[/SPOILER]

[SIZE="3"][COLOR="DarkOrchid"]Slash Commands[/COLOR][/SIZE]

[LIST]
[*] [color=#00FFFF]/coderunner[/color]: opens or closes the editor.
[/LIST]

[SIZE="3"][COLOR="DarkOrchid"]Limits[/COLOR][/SIZE]

It runs Lua only, and each edit box can hold up to 29,903 characters. [COLOR="Gray"][i](you can create another edit box with the same .lua name to combine them)[/i][/COLOR]
[LIST]
[*] The sandbox covers the code a run starts, not the rest of the UI.
[*] There's no pausing or stepping, since the game gives add-ons no debugger. [b]Stack[/b] shows the stack at the moment of an error, and a function that ends in [color=#00FFFF]return Other()[/color] leaves no line of its own in it. A watch that calls a function calls it every second while the Watch tab is open.
[*] Live checks ask the running game whether a name exists, so a name another installed add-on defines counts as existing. An existence check is only flagged when the name looks like the game's (a function, a value, [i]ZO_[/i] or all capitals).
[*] A library or add-on that already holds its own SavedVariables keeps them. Calling into it from a run can change its saved data.
[*] Saved data that skips ZO_SavedVars is a plain global table the sandbox can't see, and the game can't list an add-on's SavedVariables names in game. Code that sets a field on an existing table changes that table.
[*] The game writes saved data to disk on [color=#00FFFF]/reloadui[/color] and logout, including any change a run made to another add-on's table. Throwaway tables never reach disk, and [color=#00FFFF]/reloadui[/color] stops every run before it reloads.
[/LIST]

[center]
[SIZE="5"][COLOR="Red"]LICENSE & USAGE[/COLOR][/SIZE]

Copyright © 2026 [COLOR="#FF69B4"]@APHONlC[/COLOR]. All rights reserved. See LICENSE.md

[COLOR="Gray"][i](For permissions or inquiries, contact [COLOR="#FF69B4"]@APHONlC[/COLOR] on ESOUI.)[/i][/COLOR]

[SIZE="5"][COLOR="Red"]Credits[/COLOR][/SIZE]
[b][COLOR="Orange"]I would like to thank the following:[/COLOR][/b]
[COLOR="Gray"][i](For providing resources and their awesome projects)[/i][/COLOR]
[url="https://wiki.esoui.com/Main_Page"][color=#fa9c1b]ESOUI Wiki[/color][/url]
[url="https://github.com/esoui/esoui"][color=#fa9c1b]@sirinsidiator[/color][/url]
[url="https://www.esoui.com/downloads/info4074-ESOluaAPIintellisenseforVisualStudioCode.html"][color=#fa9c1b]@Flat-Badger-1971[/color][/url]
[url="https://www.esoui.com/downloads/info1624.html"][color=#fa9c1b]@SinusPi, @merlight, @Rhyono, @Dolgubon[/color][/url][COLOR="Gray"][i](Zgoo High Isle)[/i][/COLOR]
[url="https://www.esoui.com/downloads/info2601.html"][color=#fa9c1b]@Baertram[/color][/url][COLOR="Gray"][i](Mer Torchbug - Fixed and Improved "Variable inspector/Scripts/Events/and more")[/i][/COLOR]

[b][COLOR="Orange"]Testers & Suggestions:[/COLOR][/b]
[color="#FF69B4"]@Drakius192[/color]

[b][color=#9CD04C]Check out my other addons/projects:[/color][/b]

[url="https://www.esoui.com/downloads/fileinfo.php?id=4388#info"][color=#fa9c1b]Auto Lua Memory Cleaner[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4116#info"][color=#fa9c1b]Permanent Memento[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=3249#info"][color=#fa9c1b]Tamriel Trade Center, HarvestMap, ESO-Hub, ESOUI Auto-Updater[/color][/url] [COLOR="Gray"][i](Linux, macOS, SteamDeck, & Windows)[/i][/COLOR]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4965#info"][color=#fa9c1b]APH Search[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4964#info"][color=#fa9c1b]APH-On Manager[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4963#info"][color=#fa9c1b]APH Profiler[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4962#info"][color=#fa9c1b]APH FPS Graph[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4961#info"][color=#fa9c1b]APH CodeRunner[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4922#info"][color=#fa9c1b]Character Bound Item Hider[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4923#info"][color=#fa9c1b]One APH a Time[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4960#info"][color=#fa9c1b]ALC Benchmark[/color][/url]
[url="https://www.esoui.com/downloads/fileinfo.php?id=4917#info"][color=#fa9c1b]LibAPH[/color][/url]

[b][color=#ff3300][SIZE="4"]BUG REPORTS[/SIZE][/color][/b]
If you encounter any issues, please submit a report [url="https://www.esoui.com/portal.php?id=360&a=listbugs"]here[/url]
For feature requests, please submit them [url="https://www.esoui.com/portal.php?id=360&a=listfeatures"]here[/url]
[/center]