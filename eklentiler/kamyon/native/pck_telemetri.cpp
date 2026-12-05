// PC Kumanda — ETS2/ATS telemetri eklentisi (SCS Telemetry SDK 1.x).
// Oyunun bin\win_x64\plugins\ klasörüne kopyalanır. Değerleri "Local\PCK_Telemetri" paylaşımlı belleğine yazar,
// kumanda (eklentiler/kamyon/eklenti.py) ctypes ile okur. Düzen sabit: Python tarafındaki Tele yapısıyla aynı olmalı.
// Derleme: python -m ziglang c++ -target x86_64-windows-gnu -O2 -shared -static -Iinclude -o pck_telemetri.dll pck_telemetri.cpp
#include <windows.h>
#include <string.h>
#include <stdio.h>
#include "scssdk_telemetry.h"
#include "eurotrucks2/scssdk_eut2.h"
#include "amtrucks/scssdk_ats.h"
#include "common/scssdk_telemetry_common_configs.h"
#include "common/scssdk_telemetry_common_channels.h"
#include "common/scssdk_telemetry_common_gameplay_events.h"
#include "common/scssdk_telemetry_truck_common_channels.h"
#include "common/scssdk_telemetry_job_common_channels.h"

#pragma pack(push, 1)
struct Tele {
    scs_u32_t surum;          // 0   = 1
    scs_u32_t sayac;          // 4   her kare sonunda artar (canlılık)
    scs_u32_t oyun;           // 8   1 ETS2, 2 ATS, 0 kapandı
    scs_u32_t duraklatildi;   // 12
    double x, z;              // 16, 24  dünya konumu (m)
    float yon;                // 32  0..1 (kuzey 0, saat yönünün tersine)
    float hiz;                // 36  m/s
    float devir;              // 40
    float devir_siniri;       // 44
    scs_s32_t vites;          // 48  göstergedeki vites (0 boş, <0 geri)
    scs_s32_t vites_sayisi;   // 52
    float yakit, yakit_kap, yakit_ort, menzil;   // 56..68  L, L, L/km, km
    float hiz_siniri;         // 72  m/s (0 = yok)
    float nav_mesafe;         // 76  m
    float nav_sure;           // 80  s (gerçek)
    float cruise;             // 84  m/s (0 = kapalı)
    float asinma[5];          // 88  motor, şanzıman, kabin, şasi, tekerlek (0..1)
    float yuk_hasar;          // 108
    scs_u32_t bayrak;         // 112 bitler: Python'daki BAYRAK
    scs_u32_t oyun_zamani;    // 116 dakika (oyun içi, mutlak)
    scs_s32_t dinlenme;       // 120 sonraki mola (dakika)
    scs_u32_t teslim_zamani;  // 124 dakika (mutlak)
    float km;                 // 128 kilometre sayacı
    float yuk_kutle;          // 132 kg
    scs_u32_t plan_km;        // 136
    scs_u32_t _bos;           // 140
    scs_u64_t gelir;          // 144
    char yuk[64], kaynak_sehir[64], kaynak_sirket[64], hedef_sehir[64], hedef_sirket[64];   // 152..471
    char marka[32];           // 472
    char model[64];           // 504
    char olay[128];           // 568 son oyun olayı: "job.delivered;revenue=1234;..."
    scs_u32_t olay_sayac;     // 696
    scs_u32_t _bos2;          // 700
};                            // 704
#pragma pack(pop)

enum { MOTOR = 1, ELEKTRIK = 2, PARK = 4, KISA = 8, UZUN = 16, SOL = 32, SAG = 64, DORTLU = 128,
       YAKIT_UYARI = 256, IS_VAR = 512, YUK_YUKLU = 1024 };

static HANDLE g_harita = NULL;
static Tele *g = NULL;

static void kopyala(char *hedef, size_t n, const char *kaynak) {
    if (!kaynak) kaynak = "";
    strncpy(hedef, kaynak, n - 1);
    hedef[n - 1] = 0;
}

// ---- kanal geri çağırmaları: context = alanın adresi ya da bayrak maskesi ----
SCSAPI_VOID k_float(const scs_string_t, const scs_u32_t, const scs_value_t *const v, const scs_context_t c) {
    *(float *)c = v ? v->value_float.value : 0.0f;
}
SCSAPI_VOID k_s32(const scs_string_t, const scs_u32_t, const scs_value_t *const v, const scs_context_t c) {
    *(scs_s32_t *)c = v ? v->value_s32.value : 0;
}
SCSAPI_VOID k_u32(const scs_string_t, const scs_u32_t, const scs_value_t *const v, const scs_context_t c) {
    *(scs_u32_t *)c = v ? v->value_u32.value : 0;
}
SCSAPI_VOID k_bayrak(const scs_string_t, const scs_u32_t, const scs_value_t *const v, const scs_context_t c) {
    scs_u32_t m = (scs_u32_t)(UINT_PTR)c;
    if (v && v->value_bool.value) g->bayrak |= m; else g->bayrak &= ~m;
}
SCSAPI_VOID k_konum(const scs_string_t, const scs_u32_t, const scs_value_t *const v, const scs_context_t) {
    if (!v) return;
    g->x = v->value_dplacement.position.x;
    g->z = v->value_dplacement.position.z;
    g->yon = v->value_dplacement.orientation.heading;
}

// ---- olaylar ----
static const scs_named_value_t *bul(const scs_named_value_t *a, const char *ad) {
    for (; a && a->name; ++a)
        if (strcmp(a->name, ad) == 0) return a;
    return NULL;
}
static const char *metin(const scs_named_value_t *a, const char *ad) {
    const scs_named_value_t *x = bul(a, ad);
    return (x && x->value.type == SCS_VALUE_TYPE_string) ? x->value.value_string.value : "";
}
static double sayi(const scs_named_value_t *a, const char *ad) {
    const scs_named_value_t *x = bul(a, ad);
    if (!x) return 0;
    switch (x->value.type) {
        case SCS_VALUE_TYPE_float: return x->value.value_float.value;
        case SCS_VALUE_TYPE_double: return x->value.value_double.value;
        case SCS_VALUE_TYPE_u32: return x->value.value_u32.value;
        case SCS_VALUE_TYPE_s32: return x->value.value_s32.value;
        case SCS_VALUE_TYPE_u64: return (double)x->value.value_u64.value;
        case SCS_VALUE_TYPE_s64: return (double)x->value.value_s64.value;
        case SCS_VALUE_TYPE_bool: return x->value.value_bool.value ? 1 : 0;
        default: return 0;
    }
}

SCSAPI_VOID o_kare(const scs_event_t, const void *const, const scs_context_t) { g->sayac++; }
SCSAPI_VOID o_dur(const scs_event_t e, const void *const, const scs_context_t) {
    g->duraklatildi = (e == SCS_TELEMETRY_EVENT_paused) ? 1 : 0;
}

SCSAPI_VOID o_ayar(const scs_event_t, const void *const bilgi, const scs_context_t) {
    const scs_telemetry_configuration_t *c = (const scs_telemetry_configuration_t *)bilgi;
    const scs_named_value_t *a = c->attributes;
    if (strcmp(c->id, SCS_TELEMETRY_CONFIG_truck) == 0) {
        kopyala(g->marka, sizeof g->marka, metin(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_brand));
        kopyala(g->model, sizeof g->model, metin(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_name));
        g->yakit_kap = (float)sayi(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_fuel_capacity);
        g->devir_siniri = (float)sayi(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_rpm_limit);
        g->vites_sayisi = (scs_s32_t)sayi(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_forward_gear_count);
    } else if (strcmp(c->id, SCS_TELEMETRY_CONFIG_job) == 0) {
        if (!a || !a->name) {                       // boş öznitelik listesi = iş yok
            g->bayrak &= ~(IS_VAR | YUK_YUKLU);
            g->yuk[0] = g->kaynak_sehir[0] = g->kaynak_sirket[0] = g->hedef_sehir[0] = g->hedef_sirket[0] = 0;
            g->gelir = 0; g->teslim_zamani = 0; g->plan_km = 0; g->yuk_kutle = 0;
            return;
        }
        g->bayrak |= IS_VAR;
        if (sayi(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_is_cargo_loaded)) g->bayrak |= YUK_YUKLU; else g->bayrak &= ~YUK_YUKLU;
        kopyala(g->yuk, sizeof g->yuk, metin(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_cargo));
        kopyala(g->kaynak_sehir, sizeof g->kaynak_sehir, metin(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_source_city));
        kopyala(g->kaynak_sirket, sizeof g->kaynak_sirket, metin(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_source_company));
        kopyala(g->hedef_sehir, sizeof g->hedef_sehir, metin(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_destination_city));
        kopyala(g->hedef_sirket, sizeof g->hedef_sirket, metin(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_destination_company));
        g->gelir = (scs_u64_t)sayi(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_income);
        g->teslim_zamani = (scs_u32_t)sayi(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_delivery_time);
        g->plan_km = (scs_u32_t)sayi(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_planned_distance_km);
        g->yuk_kutle = (float)sayi(a, SCS_TELEMETRY_CONFIG_ATTRIBUTE_cargo_mass);
    }
}

SCSAPI_VOID o_oyun(const scs_event_t, const void *const bilgi, const scs_context_t) {
    const scs_telemetry_gameplay_event_t *o = (const scs_telemetry_gameplay_event_t *)bilgi;
    const scs_named_value_t *a = o->attributes;
    char tampon[128];
    int n = _snprintf(tampon, sizeof tampon, "%s", o->id);
    for (; a && a->name && n > 0 && n < (int)sizeof tampon - 8; ++a) {
        int k;
        if (a->value.type == SCS_VALUE_TYPE_string)
            k = _snprintf(tampon + n, sizeof tampon - n, ";%s=%s", a->name, a->value.value_string.value);
        else
            k = _snprintf(tampon + n, sizeof tampon - n, ";%s=%.0f", a->name, sayi(a, a->name));
        if (k < 0) break;
        n += k;
    }
    tampon[sizeof tampon - 1] = 0;
    kopyala(g->olay, sizeof g->olay, tampon);
    g->olay_sayac++;
}

#define KANAL(ad, tur, fn, ctx) p->register_for_channel(ad, SCS_U32_NIL, tur, SCS_TELEMETRY_CHANNEL_FLAG_none, fn, (scs_context_t)(ctx))

SCSAPI_RESULT scs_telemetry_init(const scs_u32_t version, const scs_telemetry_init_params_t *const params) {
    if (version != SCS_TELEMETRY_VERSION_1_00 && version != SCS_TELEMETRY_VERSION_1_01) return SCS_RESULT_unsupported;
    const scs_telemetry_init_params_v100_t *p = static_cast<const scs_telemetry_init_params_v100_t *>(params);

    g_harita = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, sizeof(Tele), "Local\\PCK_Telemetri");
    if (!g_harita) return SCS_RESULT_generic_error;
    g = (Tele *)MapViewOfFile(g_harita, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(Tele));
    if (!g) { CloseHandle(g_harita); g_harita = NULL; return SCS_RESULT_generic_error; }
    memset(g, 0, sizeof(Tele));
    g->surum = 1;
    g->oyun = strcmp(p->common.game_id, SCS_GAME_ID_ATS) == 0 ? 2 : 1;
    g->duraklatildi = 1;                            // oyun duraklatılmış başlar

    p->register_for_event(SCS_TELEMETRY_EVENT_frame_end, o_kare, NULL);
    p->register_for_event(SCS_TELEMETRY_EVENT_paused, o_dur, NULL);
    p->register_for_event(SCS_TELEMETRY_EVENT_started, o_dur, NULL);
    p->register_for_event(SCS_TELEMETRY_EVENT_configuration, o_ayar, NULL);
    if (version >= SCS_TELEMETRY_VERSION_1_01)
        p->register_for_event(SCS_TELEMETRY_EVENT_gameplay, o_oyun, NULL);

    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_world_placement, SCS_VALUE_TYPE_dplacement, k_konum, 0);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_speed, SCS_VALUE_TYPE_float, k_float, &g->hiz);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_engine_rpm, SCS_VALUE_TYPE_float, k_float, &g->devir);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_displayed_gear, SCS_VALUE_TYPE_s32, k_s32, &g->vites);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_fuel, SCS_VALUE_TYPE_float, k_float, &g->yakit);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_fuel_average_consumption, SCS_VALUE_TYPE_float, k_float, &g->yakit_ort);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_fuel_range, SCS_VALUE_TYPE_float, k_float, &g->menzil);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_navigation_speed_limit, SCS_VALUE_TYPE_float, k_float, &g->hiz_siniri);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_navigation_distance, SCS_VALUE_TYPE_float, k_float, &g->nav_mesafe);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_navigation_time, SCS_VALUE_TYPE_float, k_float, &g->nav_sure);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_cruise_control, SCS_VALUE_TYPE_float, k_float, &g->cruise);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_wear_engine, SCS_VALUE_TYPE_float, k_float, &g->asinma[0]);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_wear_transmission, SCS_VALUE_TYPE_float, k_float, &g->asinma[1]);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_wear_cabin, SCS_VALUE_TYPE_float, k_float, &g->asinma[2]);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_wear_chassis, SCS_VALUE_TYPE_float, k_float, &g->asinma[3]);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_wear_wheels, SCS_VALUE_TYPE_float, k_float, &g->asinma[4]);
    KANAL(SCS_TELEMETRY_JOB_CHANNEL_cargo_damage, SCS_VALUE_TYPE_float, k_float, &g->yuk_hasar);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_odometer, SCS_VALUE_TYPE_float, k_float, &g->km);
    KANAL(SCS_TELEMETRY_CHANNEL_game_time, SCS_VALUE_TYPE_u32, k_u32, &g->oyun_zamani);
    KANAL(SCS_TELEMETRY_CHANNEL_next_rest_stop, SCS_VALUE_TYPE_s32, k_s32, &g->dinlenme);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_engine_enabled, SCS_VALUE_TYPE_bool, k_bayrak, MOTOR);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_electric_enabled, SCS_VALUE_TYPE_bool, k_bayrak, ELEKTRIK);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_parking_brake, SCS_VALUE_TYPE_bool, k_bayrak, PARK);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_light_low_beam, SCS_VALUE_TYPE_bool, k_bayrak, KISA);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_light_high_beam, SCS_VALUE_TYPE_bool, k_bayrak, UZUN);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_lblinker, SCS_VALUE_TYPE_bool, k_bayrak, SOL);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_rblinker, SCS_VALUE_TYPE_bool, k_bayrak, SAG);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_hazard_warning, SCS_VALUE_TYPE_bool, k_bayrak, DORTLU);
    KANAL(SCS_TELEMETRY_TRUCK_CHANNEL_fuel_warning, SCS_VALUE_TYPE_bool, k_bayrak, YAKIT_UYARI);

    p->common.log(SCS_LOG_TYPE_message, "PC Kumanda telemetri: hazir (Local\\PCK_Telemetri)");
    return SCS_RESULT_ok;
}

SCSAPI_VOID scs_telemetry_shutdown(void) {
    if (g) { g->oyun = 0; UnmapViewOfFile(g); g = NULL; }
    if (g_harita) { CloseHandle(g_harita); g_harita = NULL; }
}

BOOL APIENTRY DllMain(HMODULE, DWORD, LPVOID) { return TRUE; }
