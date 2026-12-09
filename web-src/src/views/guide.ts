// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { card } from "../core/dom";

export function renderGuide(): string {
  return card(t("guide.title"), `<div class="doc">
    <p><b>${t("settings.prompt_main")}</b>${t("common.colon")}${t("guide.p1")}</p>
    <p><b>${t("settings.prompt_post")}</b>${t("common.colon")}${t("guide.p2")}</p>
    <p><b>${t("chats.test_reply")}</b>${t("common.colon")}${t("guide.p3")}</p>
    <p><b>${t("chats.edit_persona")}</b>${t("common.colon")}${t("guide.p4")}</p>
    <p>${t("guide.p5")}</p><p>${t("guide.p6")}</p><p>${t("guide.p7")}</p><p>${t("guide.p8")}</p><p>${t("guide.p9")}</p>
  </div>`);
}
