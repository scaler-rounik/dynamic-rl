Use the `browser-use` tools for this work: `browser_exec` runs Python in a persistent browser session, and `browser_screenshot` shows you the current screen. A Chromium window is already open at the applications' hub, `http://app/` (the same hub is also `http://localhost/`, and each application is on its own `http://localhost:<port>` address linked from the hub). Do everything through the apps' normal screens there, and finish the requested deliverable completely.

Working rules:

- Work through the apps' screens with the browser tools. Don't use shell commands, local files, source code, the apps' APIs, cookie or storage inspection, or network interception to read or change data.
- Stay within the hub and the applications linked from it (`http://app/`, `http://localhost/` and its `localhost` ports). Don't browse the public web.
- Take screenshots at useful points, including once the deliverable is finished.
- If an app is still loading, wait and retry instead of switching tools.

Do the work itself; don't just describe how it could be done.
