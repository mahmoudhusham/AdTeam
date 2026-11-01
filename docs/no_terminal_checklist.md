# No-terminal checklist

Every task a user may need, and the GUI path that does it. A task passes only if it can be done
with no terminal, Python, YAML, Docker or config files. "Test" names the automated check.

| # | Task | GUI path | Since | Test | Status |
|---|---|---|---|---|---|
| 1 | Check the computer is suitable and choose a speed | Setup → Hardware check → pick Speed/Balanced/Quality | P2 | `test_full_journey` | covered |
| 2 | Start the AI engine if it is stopped | Setup → AI engine → **Start it**; or the engine light on any page | P2 | `test_full_journey` (mocked) | covered |
| 3 | Download the AI models | Setup → AI models → **Download** (progress bar) | P2 | `test_full_journey` (mocked) | covered |
| 4 | Install the AI engine if it is missing | Setup → AI engine → **Install the free AI engine** → confirm (size shown) → progress → installer opens → **Check again** | P7 | `test_engine_installer_downloads_with_progress` (API, local mock) | covered (real 1 GB download not run here: Ollama is installed) |
| 5 | Explore a finished sample campaign | Setup → **Explore the demo campaign**, or Home → demo card | P2 | `test_screenshots_all_sizes` | covered |
| 6 | Create a campaign | Home → **New campaign** → 5-step wizard → **Start** | P2 | `test_full_journey` | covered |
| 7 | Get help writing the product description | Wizard step 1 → **Help me write this** | P2 | `test_full_journey` | covered |
| 8 | Leave the wizard and continue later, or delete a draft | Drafts autosave; Home → **Continue where you left off** / **Delete draft** | P2 | manual | covered |
| 9 | Follow the team while it works | Campaign → Team at work (org chart, feed, live text) | P2 | `test_full_journey` | covered |
| 10 | Approve or edit the brief | "Needs you" card → edit → **Looks good — continue** | P2 | `test_full_journey` | covered |
| 11 | Pick a creative concept or ask for another round | "Needs you" card → **Go with this one** / **Ask for another round** | P2 | `test_full_journey` (both) | covered |
| 12 | Pause, resume or cancel a run | Team at work → **Pause** / **Resume** / **Cancel** | P2 | API test | covered |
| 13 | Retry after an error | Team at work → error message → **Retry** | P2 | manual | covered |
| 14 | Read the campaign summary and likely results | Workspace → Overview | P2 | `test_full_journey` | covered |
| 15 | Read and edit ad copy, and undo an edit | Workspace → Ads & content → **Edit** / **Save** / **Undo** | P2 | `test_full_journey` | covered |
| 16 | Look up a marketing term | Hover any underlined term, or the Glossary page | P2 | screenshots | covered |
| 17 | Export the campaign pack (ZIP / PDF) or copy all ad copy | Workspace → Export → **Download campaign pack** / **Export report as PDF** / **Copy all ad copy** | P3 | `test_full_journey` (ZIP + PDF downloads) | covered |
| 17a | Approve or reject an ad; ask for another version | Workspace → Ads & content → **Approve** / **Reject** / **Make another version** | P3 | `test_full_journey` | covered |
| 17b | Review and tick compliance flags | Workspace → Compliance → **I've checked this** | P3 | `test_full_journey` | covered |
| 17c | Read the media plan, budget split and social calendar | Workspace → Plan | P3 | `test_full_journey` | covered |
| 17d | Read partner shortlists and copy an outreach draft | Workspace → Partners → **Copy** (drafts only, never sent) | P3 | `test_full_journey` | covered |
| 17e | Edit the press release, landing page or email copy | Workspace → PR / Ads & content → **Edit** / **Undo** | P3 | API test + manual | covered |
| 17f | See simulated results with ranges | Workspace → Results | P3 | `test_full_journey` | covered |
| 17g | Watch the video with captions, switch tall / square / wide, download it | Workspace → Ads & content → Video | P6 | `test_video_in_ads_tab` | covered |
| 17h | Use my own product photos in the video and make it again | Ads & content → Video → **Add your photos** / **Make the video again** | P6 | `test_video_in_ads_tab` | covered |
| 17i | Get the voice or private sketch add-on; hear the voice | Ads & content → Video → **Get it** (progress bar) / voice sample player | P6 | API test + manual | covered |
| 17j | Make a final cloud version after seeing the cost | Ads & content → Video → **Make final version (cloud)…** → cost card → **Pay about $X and make it** | P6 | `test_video_in_ads_tab` (blocked at $0); fal mocked in `test_p6` | covered (not run against real fal: no key) |
| 18 | Import real results | Campaign → Real results → drop CSV/XLSX → mapping → **Import** | P5 | `test_real_results_and_learnings` | covered |
| 19 | Compare campaigns / blind A/B | Compare → pick campaigns / **Blind A/B** | P5 | `test_compare_blind_and_experiment` | covered |
| 20 | Approve playbook changes | Learnings → proposed changes → **Approve** / **Reject** | P5 | `test_p5` (API) + `test_real_results_and_learnings` | covered |
| 21 | Change the default team (lean / full / custom) | Settings → Team → pick a card; **Change the grouping** for a custom team | P7 | `test_settings_page` | covered |
| 22 | Install the app | Double-click `AdTeam-Setup.exe` → SmartScreen **More info → Run anyway** → Install | P7 | `scripts/installed_smoke.py` (silent install + suite) | covered (silent; the click-through path is manual) |
| 23 | Hear the voice during setup | Setup → Voice → **Get it** → sample player | P7 | `test_full_journey` (step shown) | covered |
| 24 | Add or remove a cloud key | Setup → Cloud extras, or Settings → Cloud keys → **Save key** / **Remove** | P7 | `test_settings_page`, `test_keys_are_never_returned_and_not_plain_text` | covered |
| 25 | Pick the AI engine per tier (local / cloud) | Settings → AI engine | P7 | `test_settings_tiers_video_and_folders` (API) | covered |
| 26 | Set the spending limit | Settings → Spending limit → **Save** → confirm (amount shown) | P7 | `test_settings_page` | covered |
| 27 | Start a run on a paid model after seeing its cost | Wizard → **Start** → cost card → **Start and spend up to $X** | P7 | `test_paid_model_run_needs_cap_and_confirmation` (API) | covered |
| 28 | Change video quality, shapes, voice, sketches, cloud voice | Settings → Video | P7 | `test_settings_page` | covered |
| 29 | Change the campaign folder | Settings → Folders → **Save** | P7 | `test_settings_tiers_video_and_folders` | covered |
| 30 | Back up, and restore on this or another computer | Settings → Backup and restore → **Download a backup** / **Restore from a backup** → confirm | P7 | `test_settings_page`, `test_backup_and_restore_round_trip` | covered |
| 31 | Update the AI models | Settings → Model updates → **Check for update** | P7 | manual (same pull stream as Setup) | covered |
| 32 | Open the experiment tracker | Settings → Help and support → **Open experiment tracker** | P7 | `test_settings_page` | covered |
| 33 | Copy diagnostic info for support | Settings → Help and support → **Copy diagnostic info** → **Copy** | P7 | `test_settings_page` | covered |
| 34 | Take the guided tour; read the FAQ, the simulation page and the user guide | Help → **Take the tour** / Questions / "What is a simulation…" / User guide | P7 | `test_help_page_tour_and_guide` | covered |
| 35 | Close the window while a campaign runs and be told when it's done | Close the window → Windows notification → open AdTeam from the Start menu | P7 | `test_notifications_on_needs_you_and_done` (API) + manual | covered |
| 36 | Add product photos while creating a campaign | Wizard step 1 → drag photos / **Choose photos** | P7 | `test_wizard_photo_drop` | covered |
| 37 | Get a voice for a language the built-in voice lacks (e.g. Arabic) | Ads & content → Video → **Voice for this language** → **Get it** | P7 | `test_piper_id_rule_and_fallback_engine` + manual | covered |
| 38 | Uninstall | Windows Settings → Apps → AdTeam → Uninstall (campaigns kept) | P7 | `scripts/installed_smoke.py` (silent uninstall) | covered |
