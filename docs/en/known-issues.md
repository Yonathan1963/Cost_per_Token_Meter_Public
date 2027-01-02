# Known issues

[Deutsch](../de/known-issues.md) · [Back to README](../../README.md)

## KI-001 – Sign-in fails in an existing Microsoft Edge profile

**Status** · Open, workaround verified · **Observed** · 15 December 2026 on Windows 11 Pro 25H2

**Workaround:** Open the [local demo](http://localhost:8080) in Firefox, Edge InPrivate, or a new Edge profile without signing in to Microsoft. Keep the existing profile intact.

### Observations

The user could not complete token sign-in in the original Edge profile. Signing in as the demo operator worked in three comparison environments against the same local application.

| Environment | Sign-in |
| --- | --- |
| Existing Edge profile | Failed |
| Same profile after disabling EdgeKeePass | Failed |
| Edge InPrivate | Passed |
| New Edge profile without Microsoft sign-in | Passed |
| Firefox in a regular window | Passed |

### Technical context

Commit `8f49df5` fixed an earlier keyboard handler bug. The fix is included in `v0.1.1` and was loaded in the affected browser. After disabling the extension, the `#tok` field had no extension-specific CSS classes, `readonly` or `disabled` attributes. The failure persisted. Disabling the browser cache and trying `127.0.0.1` did not resolve it.

The cause remains unknown. The comparison does not establish profile corruption or implicate EdgeKeePass or Microsoft sign-in. The exact running image version was not independently recorded during this test.

### Retest and closure

1. Record the Edge version, OS and running application version. Use the same URL and demo role in the original and comparison profiles.
2. Test typing, backspace and paste separately. Record whether the field accepts and retains input.
3. Sign in with the button, then use Enter in a separate session. For `GET /api/v1/me`, record only whether a request was sent and the HTTP status.
4. Repeat the test in the affected profile after restarting the browser. Update the status once input and both sign-in methods work reliably and the comparison test still passes.

Keep tokens, authorization headers, cookies and raw network logs out of issues and commits.
