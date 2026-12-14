# OnkoBank interface conventions

## Visual identity

- Use the OnkoBank logo and project name in the header.
- Use white and `#f5f5f5` backgrounds, with `#032d71` as the primary color.
- Use the primary blue for the header, white header text, and a white backing for the logo.
- Use distinct, readable chart colors and accessible text contrast.

## Layout and navigation

- Preserve the collapsible navigation and responsive settings/results workspace.
- Keep inputs and filters on the left and results on the right on desktop.
- Stack settings above results on narrow screens.
- Reuse shared templates, layout, and partials; keep CSS and JavaScript in static assets.

## Interaction and accessibility

- Provide empty, loading, error, completed, and changed-settings states.
- Retain inputs after failures and restore submitted settings when opening saved results.
- Mark previously computed results when inputs have changed.
- Include labels, visible keyboard focus, and accessible status/error messages.
- Support mobile navigation, keyboard operation, and Escape to close the mobile menu.
- Check desktop and narrow-screen layouts when changing the interface.

## Rendering and assets

- Keep templates autoescaped. Mark only trusted server-generated markup as safe.
- Use text rendering for untrusted error messages rather than `innerHTML`.
- Include new static/template asset locations in package data when necessary.
