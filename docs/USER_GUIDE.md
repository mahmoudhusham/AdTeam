# AdTeam user guide

AdTeam is a team of AI marketers that plans a whole campaign for your product: the brief, research, strategy, creative ideas, ads, videos, a media plan, partner and PR ideas, a compliance check and a simulated launch. Everything runs on your own computer. You never need a terminal.

## 1. Install AdTeam

1. Double-click **AdTeam-Setup.exe**.
2. Windows may show a blue box saying **"Windows protected your PC"** (Microsoft SmartScreen). This appears because the installer isn't signed with a paid certificate yet. Click **More info**, check that the app is "AdTeam", then click **Run anyway**.
3. Follow the installer. It installs for your Windows account only, so it doesn't ask for an administrator password. It adds AdTeam to the Start menu and, if you tick the box, to your desktop.
4. AdTeam opens in its own window.

To remove AdTeam later: **Windows Settings → Apps → Installed apps → AdTeam → Uninstall**. Your campaigns in **Documents\AdTeam** are kept.

## 2. First-run setup

The first time AdTeam opens, a short setup walks you through everything.

![The welcome screen](01_setup_welcome_1366x768_light.png)

1. **Your computer.** AdTeam checks memory, processor and disk, and recommends a **Speed** setting. On a typical laptop (8 GB of memory) it recommends *Speed*.
2. **AI engine.** AdTeam uses Ollama, a free program that runs AI on your computer. If it isn't installed, press **Install the free AI engine**: AdTeam shows the download size, downloads the official installer and opens it. When it finishes, press **Check again**. If it's installed but stopped, press **Start it**.
3. **AI models.** Press **Download** next to each model. A progress bar shows the size and time left. The downloads only happen once.
4. **Voice.** Optionally download the voice (about 120 MB) so your videos get a voiceover. Press play to hear a sample.
5. **Cloud extras.** Optional keys for paid cloud services. Leave them blank to stay free and offline.
6. **All set.** Open the **demo campaign** to explore a finished campaign instantly, or start your own.

![The AI models step](04_setup_models_1366x768_light.png)

## 3. Make a campaign

Press **New campaign** on Home. The wizard has five steps and saves as you type.

1. **Product:** name, one-liner, description (press **Help me write this** to turn rough notes into a description), category, price, website, and your product photos (drag them in; the video uses them first).
2. **Audience and market:** countries, cities, languages, and who buys it.
3. **Goal and budget:** pick a goal card, set the budget and the dates. "I'm not sure" picks sensible defaults and says so.
4. **Brand and rules:** brand voice, words you must say or avoid, competitors, and whether the product is in a regulated category.
5. **Review and start:** check the summary, choose **Check with me at key moments** (recommended) or **Run on autopilot**, and see how long it will take on this computer. Press **Start**.

![The wizard](all_wizard_1366x768_light.png)

## 4. Watch the team at work

Each agent shows what it is doing in plain words, with a progress bar and the time left. **You can close the window**: AdTeam keeps working in the background and sends a Windows notification when your campaign is ready or needs a decision. Open AdTeam again from the Start menu to continue.

Twice during a run, a **Needs you** card appears:

- **Approve the brief.** Edit anything, then approve.
- **Pick a concept.** Read the 2–3 creative ideas, the Critic's notes and the Creative Director's recommendation. Pick one, or ask for another round.

If you chose a paid cloud AI model, AdTeam shows the cost in money before it starts, and nothing is spent until you agree.

## 5. Your campaign workspace

A finished campaign has a tab for everything:

- **Overview:** the idea, where it runs, the budget, the likely results and the top assumptions.
- **Ads & content:** every ad in a phone-frame preview. Click any line to edit it (with undo), **Make another version**, approve or reject, download. The **video** plays here with captions; you can add photos and make it again.
- **Plan:** the media plan timeline, the budget split and the social calendar.
- **Partners** and **PR:** creator ideas (always marked UNVERIFIED until you check them), outreach drafts with a Copy button, and a press release. AdTeam never sends anything.
- **Results (simulated):** ranges, a day-by-day chart, what moves the result most, and what-if sliders that update instantly.
- **Compliance:** every rule check. Flagged items need your tick before you can export.
- **Export:** the campaign pack (ZIP), the PDF report, and all ad copy.

![Results](all_results_1366x768_light.png)

## 6. How much to trust the numbers

Every simulated number is marked **SIMULATED** and shown as a range: "likely 1,200 sales (could be 700–1,900)". It's a rehearsal based on public benchmarks, good for comparing options and spotting waste, not a promise. The Help page explains this in more detail.

## 7. Teach AdTeam with real results

After your real ads run, open the campaign's **Real results** tab and drop in the export from your ads manager (CSV or Excel). AdTeam matches the columns, shows how close the simulation was, and updates what it expects next time. The **Learnings** page lists everything the team has learned; you can edit or retire any lesson and approve changes to the team's playbooks.

## 8. Settings

Open **Settings** from the top bar.

- **Speed:** Speed, Balanced or Quality.
- **Team:** the lean team (11 agents, the default), the full team (17 agents), or your own grouping. New campaigns use the team picked here. **Compare the teams** runs the team experiment.
- **AI engine:** the free local engine, or a paid cloud model for the decision makers and/or the makers.
- **Spending limit:** $0 by default, so nothing can cost money. Raising it asks you first.
- **Cloud keys:** stored encrypted for your Windows account and never shown again.
- **Video:** quality, shapes (tall, square, wide), voiceover, private sketch pictures, and the optional paid cloud voice.
- **Notifications**, **Folders**, **Model updates**.
- **Backup and restore:** one ZIP with your campaigns, learnings and settings. Use it to move to a new computer.
- **Help and support:** **Open experiment tracker** (every campaign's choices and results), and **Copy diagnostic info** to paste into a message when you ask for help. It never contains your keys.

![Settings](50_settings_1366x768_light.png)

## 9. Troubleshooting

- **"The AI engine isn't running."** Press **Start it** on Home or in Setup.
- **A run stopped with an error.** Press **Retry**: your progress is saved and the team continues where it stopped.
- **It's slow.** Pick the **Speed** setting, close other apps, and keep the laptop plugged in.
- **Out of memory.** Close other apps and use the Speed setting.
- **Something else.** Settings → Help and support → **Copy diagnostic info**, and paste it into your message.
