// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { card } from "../core/dom";

export function renderLock(): string {
  return card(t("lock.title"), `<p class="muted">${t("lock.desc")}</p>
    <label class="field"><span>${t("lock.password")}</span><input id="unlock-pw" type="password" autocomplete="current-password" placeholder="NEWHUMAN_EDIT_PASSWORD"></label>
    <div class="toolbar"><button id="unlock" class="primary">${t("lock.enter")}</button></div>
    <div id="unlock-msg" class="notice bad" hidden></div>`);
}
