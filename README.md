# Awazey and Nazarey
by Pratyush Nath

Two apps that work on your own computer. After they are installed, nothing you make leaves the computer.

- **Awazey**: text to speech, voice cloning, designing a voice, scripts, removing noise, speech to text
- **Nazarey**: subtitles, video studio, dubbing, resizing, cutting pauses, making and upscaling images

One download and one install gives you both.

## What your computer needs

| Computer | What works |
|---|---|
| Mac with an Apple chip (M1 or newer), 16 GB memory | Everything |
| Windows 10 or 11 with an NVIDIA card, 8 GB or more | Made for everything, new and still being tried out |
| Windows with another card of 4 GB or more, NVIDIA, AMD or Intel | Make an image, subtitles, video studio, brand kit, resize, pauses. Making voices is far too slow |
| Windows without such a card | Subtitles, video studio, brand kit, resize, pauses. Making voices is far too slow |

Free space: from 4 GB for subtitles only, up to 41 GB for everything.

## Install

On this page choose **Code**, then **Download ZIP**, and unzip it. On Windows, put the folder somewhere short, such as `C:\Awazey`.

**Mac:** open the Terminal app, type `bash` and a space, drag the file **Install on Mac.command** into the window and press Enter.

**Windows:** double-click **Install on Windows.bat**. If Windows shows a blue warning, check that you downloaded Awazey from this page, then choose More info and Run anyway.

The installer asks what this computer should be able to do. Pick only what you need. You can run it again later to add more.

## Open

Double-click **Awazey** or **Nazarey** on your Desktop. Each opens in a window of its own. Close the window to stop it.

If an icon is missing, run the installer again. **Start on Windows.bat** opens both apps together in one window. On a Mac, type `bash` and a space in Terminal, drag in **Start on Mac.command** and press Enter; both then open together in your browser.

## Good to know

- Both apps can be open together, but only one works at a time, because two large models do not fit in a computer's memory. The other one tells you to wait.
- The icons belong to the folder you installed from. If you move or rename that folder, run the installer again.
- If a Mac asks whether an app may open files in a folder, choose Allow. It asks for the microphone when you record a voice.
- Your clips, videos and voices are in the `data` folder on your computer. Nobody else in the team sees them.
- The team's voices come with the app. Use them only for work the speaker has agreed to, and do not share this page outside the team.
- To update, download the ZIP again, copy your `data` and `models` folders, and `drawing` if you have it, into the new folder, and run the installer.
- **Make an image** needs about 7 GB. Choose it in the installer, and the tool shows up in the menu. On Windows the installer offers it only if the computer has a graphics card with 4 GB of memory or more. On a Mac one picture takes about 1 to 2 minutes; on Windows it depends on the card.
- Subtitle styles look a little different on Windows, because some fonts exist only on a Mac.
- The licences of the models are in [CREDITS.md](CREDITS.md).
