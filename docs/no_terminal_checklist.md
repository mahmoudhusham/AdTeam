# No-terminal checklist

Every task a user may need, and the GUI path that does it. A task passes only if it can be done
with no terminal, Python, YAML, Docker or config files. "Test" names the automated check.

| # | Task | GUI path | Since | Test | Status |
|---|---|---|---|---|---|
| 1 | Check the computer is suitable and choose a speed | Setup → Hardware check → pick Speed/Balanced/Quality | P2 | `test_full_journey` | covered |
| 2 | Start the AI engine if it is stopped | Setup → AI engine → **Start it**; or the engine light on any page | P2 | `test_full_journey` (mocked) | covered |
| 3 | Download the AI models | Setup → AI models → **Download** (progress bar) | P2 | `test_full_journey` (mocked) | covered |
| 4 | Install the AI engine if it is missing | Setup → AI engine → **Get the free AI engine** | P2 (link) / P7 (installer) | manual | partial (opens download page) |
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
| 18 | Import real results | Add real results | P5 | — | not yet |
| 19 | Compare campaigns / blind A/B | Compare | P5 | — | not yet |
| 20 | Approve playbook changes | Learnings library | P5 | — | not yet |
| 21 | Change team preset | Settings → Team | P3/P5 | — | not yet |
| 22 | Install the app | Double-click `AdTeam-Setup.exe` | P7 | — | not yet |
