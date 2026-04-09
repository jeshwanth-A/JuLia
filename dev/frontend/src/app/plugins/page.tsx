"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { AppHeader } from "@/components/layout/AppHeader";
import { ComingSoon } from "@/components/common/ComingSoon";
import { PluginInstaller } from "@/components/plugins/PluginInstaller";
import { PresetPicker } from "@/components/plugins/PresetPicker";
import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { useKeyboardScroll } from "@/hooks/useKeyboardScroll";
import {
  applyPreset,
  createPluginCheckout,
  disablePlugin,
  enablePlugin,
  getCurrentUser,
  getSettings,
  getSubscriptionStatus,
  installPlugin,
  listMarketplacePlugins,
  listPlugins,
  type AuthUser,
  type PluginRecord,
  type SubscriptionStatus,
  type SettingsPayload,
  uninstallPlugin,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage, loadCachedSettings } from "@/lib/utils";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getActivePreset(settings: SettingsPayload | null): string | null {
  if (!settings || !isRecord(settings.plugins)) {
    return null;
  }
  const token = settings.plugins.active_preset;
  if (typeof token !== "string") {
    return null;
  }
  return token.trim() || null;
}

const SETTINGS_CACHE_KEY = "julia-settings-cache-v1";
const MARKETPLACE_PAGE_SIZE = 20;

function formatPrice(plugin: PluginRecord): string {
  const amount = Number(plugin.price_cents ?? 0);
  if (!Number.isFinite(amount) || amount <= 0) {
    return "Free";
  }
  const currency = String(plugin.currency ?? "usd").toUpperCase();
  return `${currency} ${(amount / 100).toFixed(2)}`;
}

function getPluginIconToken(plugin: PluginRecord): string {
  const icon = String(plugin.icon ?? "").trim();
  if (icon && icon.length <= 2) {
    return icon;
  }
  const fallback = plugin.name.trim().slice(0, 1).toUpperCase();
  return fallback || "P";
}

function isVerifiedPublisher(plugin: PluginRecord): boolean {
  const source = String(plugin.source ?? "").trim().toLowerCase();
  const author = String(plugin.author ?? "").trim().toLowerCase();
  const id = plugin.id.trim().toLowerCase();
  return (
    source.includes("official") ||
    source.includes("julia") ||
    author.includes("julia") ||
    id.startsWith("julia-") ||
    id.includes("official")
  );
}

function getPublisherName(plugin: PluginRecord): string {
  const author = String(plugin.author ?? "").trim();
  if (author) {
    return author;
  }
  return isVerifiedPublisher(plugin) ? "Forge" : "Independent creator";
}

function getAccessLabel(user: AuthUser | null): string {
  if (!user) {
    return "Buyer";
  }
  if (user.is_admin && user.is_seller) {
    return "Developer";
  }
  if (user.is_admin) {
    return "Admin";
  }
  if (user.is_seller) {
    return "Seller";
  }
  return "Buyer";
}

export default function PluginsPage() {
  useGlobalShortcuts();
  useKeyboardScroll();

  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [plugins, setPlugins] = useState<PluginRecord[]>([]);
  const [marketplace, setMarketplace] = useState<PluginRecord[]>([]);
  const [settings, setSettings] = useState<SettingsPayload | null>(() =>
    loadCachedSettings<SettingsPayload>(SETTINGS_CACHE_KEY),
  );
  const [subscription, setSubscription] = useState<SubscriptionStatus | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyPluginId, setBusyPluginId] = useState<string | null>(null);
  const [marketActionId, setMarketActionId] = useState<string | null>(null);
  const [applyingPreset, setApplyingPreset] = useState<string | null>(null);
  const [checkoutPluginId, setCheckoutPluginId] = useState<string | null>(null);
  const [marketplacePage, setMarketplacePage] = useState(1);
  const [marketplaceTotal, setMarketplaceTotal] = useState(0);
  const [isLoadingMoreMarketplace, setIsLoadingMoreMarketplace] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [installedFilter, setInstalledFilter] = useState<"all" | "installed" | "not_installed">("all");

  const loadPageData = useCallback(async (signal?: AbortSignal) => {
    const userPayload = await getCurrentUser(signal).catch(() => null);
    const resolvedUser = userPayload?.user ?? null;
    setCurrentUser(resolvedUser);

    if (!resolvedUser?.is_admin) {
      setPlugins([]);
      setMarketplace([]);
      setMarketplacePage(1);
      setMarketplaceTotal(0);
      setSubscription(null);
      return;
    }

    const [pluginResponse, settingsPayload, marketplacePayload, subscriptionPayload] = await Promise.all([
      listPlugins(signal),
      getSettings(signal),
      listMarketplacePlugins(1, MARKETPLACE_PAGE_SIZE, signal),
      getSubscriptionStatus(signal),
    ]);
    setPlugins(pluginResponse.plugins ?? []);
    setSettings(settingsPayload);
    setMarketplace(marketplacePayload.items ?? []);
    setMarketplacePage(1);
    setMarketplaceTotal(Number(marketplacePayload.total ?? (marketplacePayload.items ?? []).length));
    setSubscription(subscriptionPayload);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    (async () => {
      setIsLoading(true);
      setError(null);
      try {
        await loadPageData(controller.signal);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          const message = getErrorMessage(cause, "Unexpected plugin error.");
          setError(message);
          toast.error(message);
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [loadPageData]);

  useEffect(() => {
    if (typeof window === "undefined" || !settings) {
      return;
    }
    window.localStorage.setItem(SETTINGS_CACHE_KEY, JSON.stringify(settings));
  }, [settings]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const urlParams = new URLSearchParams(window.location.search);
      if (urlParams.get("success") === "true") {
        toast.success("Purchase successful! Your package is ready to install.");
        window.history.replaceState({}, "", window.location.pathname);
      } else if (urlParams.get("canceled") === "true") {
        toast.error("Purchase was canceled.");
        window.history.replaceState({}, "", window.location.pathname);
      }
    }
  }, []);

  const handleToggle = useCallback(async (plugin: PluginRecord) => {
    setBusyPluginId(plugin.id);
    setError(null);
    try {
      const updated = plugin.enabled ? await disablePlugin(plugin.id) : await enablePlugin(plugin.id);
      setPlugins((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      toast.success(`${plugin.name} ${plugin.enabled ? "disabled" : "enabled"}.`);
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected plugin error.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyPluginId(null);
    }
  }, []);

  const handleApplyPreset = useCallback(async (presetId: string) => {
    setApplyingPreset(presetId);
    setError(null);
    try {
      await applyPreset(presetId);
      const updatedSettings = await getSettings();
      setSettings(updatedSettings);
      toast.success("Preset applied.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected plugin error.");
      setError(message);
      toast.error(message);
    } finally {
      setApplyingPreset(null);
    }
  }, []);

  const handleInstallMarketplacePlugin = useCallback(async (pluginId: string) => {
    const token = pluginId.trim();
    if (!token) {
      return;
    }
    setMarketActionId(`install:${token}`);
    setError(null);
    try {
      const installed = await installPlugin(token);
      setPlugins((current) => {
        const index = current.findIndex((item) => item.id === installed.id);
        if (index >= 0) {
          const next = [...current];
          next[index] = installed;
          return next;
        }
        return [...current, installed];
      });
      const refreshed = await listMarketplacePlugins(1, marketplacePage * MARKETPLACE_PAGE_SIZE);
      setMarketplace(refreshed.items ?? []);
      setMarketplaceTotal(Number(refreshed.total ?? (refreshed.items ?? []).length));
      toast.success(`${installed.name} installed.`);
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected plugin error.");
      setError(message);
      toast.error(message);
    } finally {
      setMarketActionId(null);
    }
  }, [marketplacePage]);

  const handleUninstallMarketplacePlugin = useCallback(async (pluginId: string) => {
    const token = pluginId.trim();
    if (!token) {
      return;
    }
    setMarketActionId(`uninstall:${token}`);
    setBusyPluginId(token);
    setError(null);
    try {
      await uninstallPlugin(token);
      setPlugins((current) => current.filter((item) => item.id !== token));
      setMarketplace((current) =>
        current.map((item) =>
          item.id === token
            ? {
                ...item,
                installed: false,
                enabled: false,
                loaded: false,
              }
            : item,
        ),
      );
      toast.success("Package uninstalled.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected plugin error.");
      setError(message);
      toast.error(message);
    } finally {
      setMarketActionId(null);
      setBusyPluginId(null);
    }
  }, []);

  const handleCheckout = useCallback(async (plugin: PluginRecord) => {
    setCheckoutPluginId(plugin.id);
    setError(null);
    try {
      const response = await createPluginCheckout(plugin.id);
      if (response.checkout_url && typeof window !== "undefined") {
        window.open(response.checkout_url, "_blank", "noopener,noreferrer");
      }
      const updatedSubscription = await getSubscriptionStatus();
      setSubscription(updatedSubscription);
      toast.success(`Checkout started for ${plugin.name}.`);
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected plugin error.");
      setError(message);
      toast.error(message);
    } finally {
      setCheckoutPluginId(null);
    }
  }, []);

  const handleLoadMoreMarketplace = useCallback(async () => {
    if (isLoadingMoreMarketplace || marketplace.length >= marketplaceTotal) {
      return;
    }
    const nextPage = marketplacePage + 1;
    setIsLoadingMoreMarketplace(true);
    setError(null);
    try {
      const payload = await listMarketplacePlugins(nextPage, MARKETPLACE_PAGE_SIZE);
      const items = payload.items ?? [];
      setMarketplace((current) => {
        const existing = new Set(current.map((item) => item.id));
        const additions = items.filter((item) => !existing.has(item.id));
        return [...current, ...additions];
      });
      setMarketplacePage(Number(payload.page ?? nextPage));
      setMarketplaceTotal(Number(payload.total ?? marketplaceTotal));
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected plugin error.");
      setError(message);
      toast.error(message);
    } finally {
      setIsLoadingMoreMarketplace(false);
    }
  }, [isLoadingMoreMarketplace, marketplace.length, marketplacePage, marketplaceTotal]);

  const presets = useMemo(() => plugins.filter((plugin) => plugin.type === "preset"), [plugins]);
  const activePreset = getActivePreset(settings);
  const normalizedSearch = searchTerm.trim().toLowerCase();
  const pluginCategories = useMemo(() => {
    const categories = new Set<string>();
    plugins.forEach((plugin) => categories.add(plugin.type));
    marketplace.forEach((plugin) => categories.add(plugin.type));
    return ["all", ...Array.from(categories).sort((left, right) => left.localeCompare(right))];
  }, [marketplace, plugins]);
  const installedPluginIds = useMemo(() => new Set(plugins.map((plugin) => plugin.id)), [plugins]);
  const matchesPluginFilter = useCallback(
    (plugin: PluginRecord) => {
      const matchesCategory = categoryFilter === "all" || plugin.type === categoryFilter;
      if (!matchesCategory) {
        return false;
      }
      const isInstalled = plugin.installed || installedPluginIds.has(plugin.id);
      if (installedFilter === "installed" && !isInstalled) {
        return false;
      }
      if (installedFilter === "not_installed" && isInstalled) {
        return false;
      }
      if (!normalizedSearch) {
        return true;
      }
      const token = `${plugin.name} ${plugin.description} ${plugin.id} ${plugin.type} ${plugin.author ?? ""}`.toLowerCase();
      return token.includes(normalizedSearch);
    },
    [categoryFilter, installedFilter, installedPluginIds, normalizedSearch],
  );
  const filteredPlugins = useMemo(() => plugins.filter(matchesPluginFilter), [matchesPluginFilter, plugins]);
  const filteredMarketplace = useMemo(
    () => marketplace.filter(matchesPluginFilter),
    [marketplace, matchesPluginFilter],
  );
  const hasMoreMarketplace = marketplace.length < marketplaceTotal;
  const purchasedPluginIds = useMemo(() => subscription?.purchased_plugin_ids ?? [], [subscription?.purchased_plugin_ids]);
  const ownedPackageCount = useMemo(
    () => new Set([...purchasedPluginIds, ...plugins.map((plugin) => plugin.id)]).size,
    [plugins, purchasedPluginIds],
  );
  const accessLabel = getAccessLabel(currentUser);
  const planLabel = subscription?.plan_id ? subscription.plan_id.toUpperCase() : "FREE";

  if (!isLoading && !currentUser?.is_admin) {
    return <ComingSoon />;
  }

  return (
    <main className="route-shell app-bg">
      <AppHeader
        title="Marketplace"
        subtitle="Browse trusted packages, manage entitlements, and jump into the right commerce lane for your role."
        backLink={{ href: "/workspace", label: "Back" }}
      />

      <section className="route-content route-content--scrollable" data-keyboard-scroll="true" tabIndex={0}>
        {error && <p className="route-error">{error}</p>}

        <section className="route-grid-3">
          <article className="route-card route-stack">
            <span className="route-label">Catalog</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>{marketplaceTotal || marketplace.length}</h2>
            <p className="route-empty">Packages ready for discovery, purchase, and install.</p>
          </article>
          <article className="route-card route-stack">
            <span className="route-label">Owned</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>{ownedPackageCount}</h2>
            <p className="route-empty">Installed or purchased items available on this account.</p>
          </article>
          <article className="route-card route-stack">
            <span className="route-label">Account lane</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>{accessLabel}</h2>
            <p className="route-empty">Plan {planLabel} {subscription?.status ? `• ${subscription.status}` : ""}</p>
          </article>
        </section>

        <section className="route-grid-2">
          <article className="route-card route-stack">
            <span className="route-label">Receipts and ownership</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>Track purchases cleanly</h2>
            <p className="route-empty">
              Review billing, usage, owned packages, and session access from one settings surface.
            </p>
            <div className="route-inline">
              <Link className="route-btn route-btn--primary route-btn--small" href="/settings">
                Open Settings
              </Link>
              <span className="route-chip">{purchasedPluginIds.length} paid item{purchasedPluginIds.length === 1 ? "" : "s"}</span>
            </div>
          </article>

          <article className="route-card route-stack">
            <span className="route-label">Creator tools</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>
              {currentUser?.is_seller ? "Manage your listings" : "Sell on Forge"}
            </h2>
            <p className="route-empty">
              {currentUser?.is_seller
                ? "Switch into the seller console to create listings, handle submissions, and monitor payouts."
                : "Seller workflows live in their own console so the buyer store stays focused and polished."}
            </p>
            <div className="route-inline">
              <Link
                className="route-btn route-btn--primary route-btn--small"
                href={currentUser?.is_seller ? "/seller" : "/seller/onboarding"}
              >
                {currentUser?.is_seller ? "Open Seller Console" : "Start Seller Onboarding"}
              </Link>
              {(currentUser?.is_seller || currentUser?.is_admin) ? (
                <Link className="route-btn route-btn--secondary route-btn--small" href="/seller/listings/new">
                  New Listing
                </Link>
              ) : null}
            </div>
          </article>
        </section>

        <section className="route-card plugins-toolbar">
          <label className="route-field">
            <span className="route-label">Search packages</span>
            <input
              className="route-input"
              onChange={(event) => setSearchTerm(event.target.value)}
              placeholder="Search by name, description, or id"
              type="search"
              value={searchTerm}
            />
          </label>
          <div className="plugins-filter-chips" aria-label="Package categories" role="group">
            {pluginCategories.map((category) => {
              const isActive = categoryFilter === category;
              return (
                <button
                  aria-pressed={isActive}
                  className={`route-chip plugin-filter-chip ${isActive ? "plugin-filter-chip--active" : ""}`}
                  key={category}
                  onClick={() => setCategoryFilter(category)}
                  type="button"
                >
                  {category === "all" ? "All" : category}
                </button>
              );
            })}
          </div>
          <div className="plugins-filter-chips" aria-label="Marketplace view" role="group">
            {[
              { id: "all", label: "Discover" },
              { id: "installed", label: "My Library" },
            ].map((entry) => {
              const isActive = installedFilter === entry.id || (installedFilter === "not_installed" && entry.id === "all");
              return (
                <button
                  aria-pressed={isActive}
                  className={`route-chip plugin-filter-chip ${isActive ? "plugin-filter-chip--active" : ""}`}
                  key={entry.id}
                  onClick={() => setInstalledFilter(entry.id as "all" | "installed")}
                  type="button"
                >
                  {entry.label}
                </button>
              );
            })}
          </div>
        </section>

        {installedFilter === "installed" ? (
          <section className="route-card" style={{ padding: 0, background: "transparent", border: "none" }}>
            <h2 className="route-card-title" style={{ marginBottom: "1rem" }}>My Library</h2>
            {isLoading ? (
              <div className="route-skeleton-grid" aria-busy="true" aria-live="polite">
                {Array.from({ length: 2 }).map((_, index) => (
                  <article className="route-card route-stack route-skeleton--card" key={`installed-plugin-skeleton-${index}`}>
                    <div className="route-skeleton route-skeleton--title" />
                    <div className="route-skeleton route-skeleton--text" />
                    <div className="route-skeleton route-skeleton--line" />
                    <div className="route-skeleton route-skeleton--button" />
                  </article>
                ))}
              </div>
            ) : filteredPlugins.length === 0 ? (
              <p className="route-empty">You haven&apos;t installed any packages yet.</p>
            ) : (
              <div className="route-grid-2">
                {filteredPlugins.map((plugin) => {
                  const isBusy = busyPluginId === plugin.id;
                  const isUninstalling = marketActionId === `uninstall:${plugin.id}`;
                  return (
                    <article
                      className={`route-card route-stack plugin-market-card ${plugin.enabled ? "plugin-market-card--active" : ""}`}
                      key={plugin.id}
                    >
                      <div
                        className="route-inline plugin-market-card__header"
                        style={{ justifyContent: "space-between", alignItems: "flex-start" }}
                      >
                        <div className="route-inline">
                          <span aria-hidden className="plugin-market-card__icon" style={{ fontSize: "1.5rem" }}>
                            {getPluginIconToken(plugin)}
                          </span>
                          <div>
                            <h3 className="ui-block-title" style={{ fontSize: "1.1rem" }}>{plugin.name}</h3>
                            <p className="route-empty" style={{ fontSize: "0.8rem" }}>{plugin.id}</p>
                          </div>
                        </div>
                        <div className="route-inline">
                          <span className="route-chip" style={{ background: "var(--color-bg-tertiary)" }}>{plugin.type}</span>
                        </div>
                      </div>
                      <p className="route-empty">{plugin.description}</p>
                      
                      <div className="route-inline" style={{ marginTop: "auto", paddingTop: "1rem", borderTop: "1px solid var(--color-border-subtle)" }}>
                        <div className="route-inline" style={{ flex: 1 }}>
                          <span className="route-chip" style={{ background: plugin.enabled ? "rgba(0,255,0,0.1)" : "var(--color-bg-secondary)", color: plugin.enabled ? "var(--color-success)" : "inherit" }}>
                            {plugin.enabled ? "Active" : "Inactive"}
                          </span>
                          <span className="route-chip">{plugin.version || "v1"}</span>
                        </div>
                        <div className="route-inline" style={{ justifyContent: "flex-end" }}>
                          <PluginInstaller
                            onUninstall={(pluginId) => void handleUninstallMarketplacePlugin(pluginId)}
                            pending={isUninstalling}
                            plugin={plugin}
                          />
                          <Link className="route-btn route-btn--secondary route-btn--small" href={`/plugins/${encodeURIComponent(plugin.id)}`}>
                            Settings
                          </Link>
                          <button
                            className={`route-btn route-btn--small ${plugin.enabled ? "route-btn--secondary" : "route-btn--primary"}`}
                            disabled={isBusy}
                            onClick={() => handleToggle(plugin)}
                            type="button"
                          >
                            {isBusy ? "Saving..." : plugin.enabled ? "Disable" : "Enable"}
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
            
            <section className="route-card" style={{ marginTop: "2rem" }}>
              <h2 className="route-card-title">Preset Picker</h2>
              <p className="route-card-description">Switch active preset configurations for your library.</p>
              <PresetPicker
                activePreset={activePreset}
                applyingPreset={applyingPreset}
                disabled={isLoading}
                onApply={handleApplyPreset}
                presets={presets}
              />
            </section>
          </section>
        ) : (
          <section className="route-card" style={{ padding: 0, background: "transparent", border: "none" }}>
            <h2 className="route-card-title" style={{ marginBottom: "1rem" }}>Trending in Marketplace</h2>
            {isLoading ? (
              <div className="route-skeleton-grid" aria-busy="true" aria-live="polite">
                {Array.from({ length: 4 }).map((_, index) => (
                  <article className="route-card route-stack route-skeleton--card" key={`marketplace-skeleton-${index}`}>
                    <div className="route-skeleton route-skeleton--title" />
                    <div className="route-skeleton route-skeleton--text" />
                    <div className="route-skeleton route-skeleton--line" />
                    <div className="route-skeleton route-skeleton--button" />
                  </article>
                ))}
              </div>
            ) : filteredMarketplace.length === 0 ? (
              <p className="route-empty">No packages match your search in the marketplace.</p>
            ) : (
              <div className="route-stack">
                <div className="route-grid-2">
                  {filteredMarketplace.map((plugin) => {
                    const isInstalled = plugin.installed || installedPluginIds.has(plugin.id);
                    const requiresCheckout = Number(plugin.price_cents ?? 0) > 0;
                    const installActionId = `install:${plugin.id}`;
                    const uninstallActionId = `uninstall:${plugin.id}`;
                    const isInstalling = marketActionId === installActionId;
                    const isUninstalling = marketActionId === uninstallActionId;
                    const isCheckingOut = checkoutPluginId === plugin.id;
                    const installerPlugin = { ...plugin, installed: isInstalled };
                    const isVerified = isVerifiedPublisher(plugin);
                    const publisher = getPublisherName(plugin);
                    
                    return (
                      <article
                        className={`route-card route-stack plugin-market-card`}
                        style={{ borderColor: isInstalled ? "color-mix(in srgb, var(--app-accent) 30%, var(--app-border) 70%)" : undefined }}
                        key={`market-${plugin.id}`}
                      >
                        <div
                          className="route-inline plugin-market-card__header"
                          style={{ justifyContent: "space-between", alignItems: "flex-start" }}
                        >
                          <div className="route-inline">
                            <span aria-hidden className="plugin-market-card__icon" style={{ fontSize: "1.75rem", background: "var(--color-bg-secondary)", padding: "0.5rem", borderRadius: 0 }}>
                              {getPluginIconToken(plugin)}
                            </span>
                            <div>
                              <Link href={`/plugins/${encodeURIComponent(plugin.id)}`} style={{ textDecoration: "none" }}>
                                <h3 className="ui-block-title" style={{ fontSize: "1.1rem" }}>
                                  {plugin.name}
                                </h3>
                              </Link>
                              <p className="route-empty" style={{ fontSize: "0.82rem", marginTop: "0.25rem" }}>
                                By {publisher}
                              </p>
                            </div>
                          </div>
                          <div className="route-inline" style={{ justifyContent: "flex-end" }}>
                            {isVerified ? <span className="route-chip">Verified</span> : null}
                            {isInstalled ? <span className="route-chip">Owned</span> : null}
                            <span className="route-chip">{plugin.type}</span>
                            <span className="route-chip">{plugin.version || "v1"}</span>
                          </div>
                        </div>
                        
                        <p className="route-empty" style={{ margin: "0.5rem 0", color: "var(--color-text)", flex: 1 }}>{plugin.description}</p>
                        
                        <div className="route-inline" style={{ marginTop: "1rem", paddingTop: "1rem", borderTop: "1px solid var(--color-border-subtle)", justifyContent: "space-between" }}>
                          <div className="route-inline">
                            <span className="route-chip" style={{ background: "transparent", border: "1px solid var(--color-border-subtle)", fontWeight: "bold", fontSize: "1rem" }}>
                              {formatPrice(plugin)}
                            </span>
                            <span className="route-empty" style={{ fontSize: "0.82rem" }}>
                              {requiresCheckout && !isInstalled ? "Secure checkout" : isInstalled ? "Ready to use" : "Instant install"}
                            </span>
                          </div>
                          <div className="route-inline">
                            <Link className="route-btn route-btn--secondary route-btn--small" href={`/plugins/${encodeURIComponent(plugin.id)}`}>
                              Details
                            </Link>
                            {requiresCheckout && !isInstalled ? (
                              <button
                                className="route-btn route-btn--primary route-btn--small"
                                disabled={isCheckingOut}
                                onClick={() => void handleCheckout(plugin)}
                                type="button"
                              >
                                {isCheckingOut ? "Opening checkout..." : "Buy Now"}
                              </button>
                            ) : (
                              <PluginInstaller
                                onInstall={(pluginId) => void handleInstallMarketplacePlugin(pluginId)}
                                onUninstall={(pluginId) => void handleUninstallMarketplacePlugin(pluginId)}
                                pending={isInstalling || isUninstalling}
                                plugin={installerPlugin}
                              />
                            )}
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
                {hasMoreMarketplace && (
                  <div style={{ display: "flex", justifyContent: "center", marginTop: "1rem" }}>
                    <button
                      aria-label="Load more marketplace packages"
                      className="route-btn route-btn--secondary"
                      disabled={isLoadingMoreMarketplace}
                      onClick={() => void handleLoadMoreMarketplace()}
                      type="button"
                    >
                      {isLoadingMoreMarketplace ? "Loading..." : "Load More"}
                    </button>
                  </div>
                )}
              </div>
            )}
          </section>
        )}

        <section className="route-grid-2">
          <article className="route-card route-stack">
            <span className="route-label">Library</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>Jump back into what you own</h2>
            <p className="route-empty">
              Installed tools, presets, and purchased packages stay grouped in your library so buyer flows do not mix with seller tasks.
            </p>
            <div className="route-inline">
              <button className="route-btn route-btn--primary route-btn--small" onClick={() => setInstalledFilter("installed")} type="button">
                View My Library
              </button>
              <Link className="route-btn route-btn--secondary route-btn--small" href="/settings">
                Open Billing
              </Link>
            </div>
          </article>

          <article className="route-card route-stack">
            <span className="route-label">Projects</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>Need a place to install?</h2>
            <p className="route-empty">
              Create a project first, then come back to enable packages inside a real workspace instead of hunting through settings.
            </p>
            <div className="route-inline">
              <Link className="route-btn route-btn--primary route-btn--small" href="/workspace?panel=project-hub&new=1">
                Create Project
              </Link>
              <Link className="route-btn route-btn--secondary route-btn--small" href="/workspace?panel=project-hub">
                Browse Project Hub
              </Link>
            </div>
          </article>
        </section>
      </section>
    </main>
  );
}
