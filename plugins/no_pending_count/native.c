// SPDX-License-Identifier: GPL-3.0-or-later
// No count or dot for incoming friend requests, and none on the Home button for message requests.
// The row of the message requests keeps its number: Phoenix shows no row without it. A setting also hides the label
// of an offer on the Nitro row, from a table of its own.

#include "native.addr.h"

static void np_install(const struct native_build *b) {
    if (!native_on("NoPendingCount")) return;
    struct native_build some = *b;
    if (!native_setting_on("NoPendingCount", "messageRequests", 1)) some.patch[NP_FRIENDS] = (struct native_patch){0};
    if (native_patch_all(&some)) {
        fprintf(stderr, "[wyzcord] NoPendingCount: couldn't patch the counts, off\n");
        return;
    }
    LOG("NoPendingCount: counts hidden\n");
}

static void npn_install(const struct native_build *b) {
    if (!native_on("NoPendingCount")) return;
    LOG("NoPendingCount: Nitro offers %s\n", native_patch_all(b) ? "not hidden" : "hidden");
}

NATIVE_PLUGIN(no_pending_count, "NoPendingCount", NP_BUILDS, NP_NFN, NP_NDATA, np_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&no_pending_count)
NATIVE_PLUGIN_IF(no_pending_offers, "NoPendingCount", "nitroOffers", NPN_BUILDS, NPN_NFN, NPN_NDATA, npn_install);
#undef NATIVE_PLUGINS
#define NATIVE_PLUGINS (&no_pending_offers)
