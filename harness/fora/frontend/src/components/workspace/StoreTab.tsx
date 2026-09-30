"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { PluginInstaller } from "@/components/plugins/PluginInstaller";
import {
  createPluginCheckout,
  getCurrentUser,
  getSubscriptionStatus,
  installPlugin,
  listMarketplacePlugins,
  listPlugins,
  uninstallPlugin,
  type AuthUser,
  type PluginRecord,
  type SubscriptionStatus,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

const STORE_PREVIEW_SIZE = 8;

function formatPrice(plugin: PluginRecord): string {
  const amount = Number(plugin.price_cents ?? 0);
  if (!Number.isFinite(amount) || amount <= 0) {
    return "Free";
  }
  const currency = String(plugin.currency ?? "usd").toUpperCase();
  return `${currency} ${(amount / 100).toFixed(2)}`;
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

function isSkillPackage(plugin: PluginRecord): boolean {
  const fields = [
    plugin.id,
    plugin.name,
    plugin.type,
  ].map((value) => String(value ?? "").trim().toLowerCase());
  return fields.some((value) => value === "skill" || value === "skills" || value.includes("-skill") || value.includes("_skill"));
}

export function StoreTab() {
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [subscription, setSubscription] = useState<SubscriptionStatus | null>(null);
  const [installedPlugins, setInstalledPlugins] = useState<PluginRecord[]>([]);
  const [marketplace, setMarketplace] = useState<PluginRecord[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [marketActionId, setMarketActionId] = useState<string | null>(null);
  const [checkoutPluginId, setCheckoutPluginId] = useState<string | null>(null);

  const loadStore = useCallback(async (signal?: AbortSignal) => {
    const [pluginResponse, marketplaceResponse, subscriptionResponse, userResponse] =
      await Promise.all([
        listPlugins(signal),
        listMarketplacePlugins(1, STORE_PREVIEW_SIZE, signal),
        getSubscriptionStatus(signal),
        getCurrentUser(signal).catch(() => null),
      ]);

    setInstalledPlugins((pluginResponse.plugins ?? []).filter((plugin) => !isSkillPackage(plugin)));
    setMarketplace((marketplaceResponse.items ?? []).filter((plugin) => !isSkillPackage(plugin)));
    setSubscription(subscriptionResponse);
    setCurrentUser(userResponse?.user ?? null);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setIsLoading(true);
      setError(null);
      try {
        await loadStore(controller.signal);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load marketplace."));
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
  }, [loadStore]);

  const installedPluginIds = useMemo(
    () => new Set(installedPlugins.map((plugin) => plugin.id)),
    [installedPlugins],
  );
  const purchasedPluginIds = useMemo(
    () => new Set(subscription?.purchased_plugin_ids ?? []),
    [subscription?.purchased_plugin_ids],
  );
  const ownedCount = useMemo(() => {
    const ids = new Set<string>(subscription?.purchased_plugin_ids ?? []);
    installedPlugins.forEach((plugin) => ids.add(plugin.id));
    return ids.size;
  }, [installedPlugins, subscription?.purchased_plugin_ids]);
  const accessLabel = getAccessLabel(currentUser);
  const normalizedSearch = searchTerm.trim().toLowerCase();

  const filteredMarketplace = useMemo(() => {
    if (!normalizedSearch) {
      return marketplace;
    }
    return marketplace.filter((plugin) => {
      const haystack = [
        plugin.name,
        plugin.description,
        plugin.author,
        plugin.type,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(normalizedSearch);
    });
  }, [marketplace, normalizedSearch]);

  const handleInstall = useCallback(async (pluginId: string) => {
    const token = pluginId.trim();
    if (!token) {
      return;
    }
    setMarketActionId(`install:${token}`);
    setError(null);
    try {
      const installed = await installPlugin(token);
      setInstalledPlugins((current) => {
        const index = current.findIndex((item) => item.id === installed.id);
        if (index >= 0) {
          const next = [...current];
          next[index] = installed;
          return next;
        }
        return [...current, installed];
      });
      setMarketplace((current) =>
        current.map((item) =>
          item.id === token
            ? {
                ...item,
                installed: true,
                enabled: installed.enabled,
                loaded: installed.loaded,
              }
            : item,
        ),
      );
      toast.success(`${installed.name} installed.`);
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to install package.");
      setError(message);
      toast.error(message);
    } finally {
      setMarketActionId(null);
    }
  }, []);

  const handleUninstall = useCallback(async (pluginId: string) => {
    const token = pluginId.trim();
    if (!token) {
      return;
    }
    setMarketActionId(`uninstall:${token}`);
    setError(null);
    try {
      await uninstallPlugin(token);
      setInstalledPlugins((current) => current.filter((item) => item.id !== token));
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
      const message = getErrorMessage(cause, "Failed to uninstall package.");
      setError(message);
      toast.error(message);
    } finally {
      setMarketActionId(null);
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
      const message = getErrorMessage(cause, "Failed to start checkout.");
      setError(message);
      toast.error(message);
    } finally {
      setCheckoutPluginId(null);
    }
  }, []);

  return (
    <div className="route-stack">
      {error ? <p className="route-error">{error}</p> : null}

      <section className="route-card route-stack">
        <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
          <div className="route-stack" style={{ gap: 6 }}>
            <span className="route-label">Marketplace</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>Installable packages inside the workspace</h2>
            <p className="route-copy" style={{ margin: 0 }}>
              Browse live packages, install free tools instantly, and start checkout for paid listings without leaving the workspace.
            </p>
          </div>
          <div className="route-inline" style={{ justifyContent: "flex-end" }}>
            <span className="route-chip">{accessLabel}</span>
            <span className="route-chip">{subscription?.plan_id ? subscription.plan_id.toUpperCase() : "FREE"}</span>
            <span className="route-chip">{ownedCount} owned</span>
          </div>
        </div>

        <div className="route-grid-3">
          <article className="route-card route-stack">
            <span className="route-label">Installed</span>
            <h3 className="route-card-title" style={{ marginBottom: 0 }}>{installedPlugins.length}</h3>
            <p className="route-empty">Packages already active on this account.</p>
          </article>
          <article className="route-card route-stack">
            <span className="route-label">Available now</span>
            <h3 className="route-card-title" style={{ marginBottom: 0 }}>{marketplace.length}</h3>
            <p className="route-empty">Marketplace listings loaded into the store preview.</p>
          </article>
          <article className="route-card route-stack">
            <span className="route-label">Commerce lane</span>
            <h3 className="route-card-title" style={{ marginBottom: 0 }}>{subscription?.status ?? "inactive"}</h3>
            <p className="route-empty">Billing and ownership status for this signed-in account.</p>
          </article>
        </div>

        <div className="route-grid-2">
          <label className="route-field">
            <span className="route-label">Search packages</span>
            <input
              className="route-input"
              onChange={(event) => setSearchTerm(event.target.value)}
              placeholder="Search by name, description, publisher, or type"
              type="search"
              value={searchTerm}
            />
          </label>

          <div className="route-inline" style={{ justifyContent: "flex-end", alignItems: "flex-end" }}>
            <Link className="route-btn route-btn--primary route-btn--small" href="/plugins">
              Open full store
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/settings">
              Settings & billing
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/workspace?panel=projects">
              Projects
            </Link>
          </div>
        </div>
      </section>

      <section className="route-card route-stack">
        <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center", gap: 12 }}>
          <div>
            <span className="route-label">Featured packages</span>
            <h2 className="route-card-title" style={{ marginBottom: 0 }}>Ready for buyers</h2>
          </div>
          <span className="route-chip">{filteredMarketplace.length} results</span>
        </div>

        {isLoading ? (
          <div className="route-skeleton-grid" aria-busy="true" aria-live="polite">
            {Array.from({ length: 4 }).map((_, index) => (
              <article className="route-card route-stack route-skeleton--card" key={`store-skeleton-${index}`}>
                <div className="route-skeleton route-skeleton--title" />
                <div className="route-skeleton route-skeleton--text" />
                <div className="route-skeleton route-skeleton--button" />
              </article>
            ))}
          </div>
        ) : filteredMarketplace.length === 0 ? (
          <div className="ops-empty-panel">No packages match your current search.</div>
        ) : (
          <div className="route-grid-2">
            {filteredMarketplace.map((plugin) => {
              const isInstalled = plugin.installed || installedPluginIds.has(plugin.id);
              const isOwned = isInstalled || purchasedPluginIds.has(plugin.id);
              const requiresCheckout = Number(plugin.price_cents ?? 0) > 0 && !isOwned;
              const installActionId = `install:${plugin.id}`;
              const uninstallActionId = `uninstall:${plugin.id}`;
              const isInstalling = marketActionId === installActionId;
              const isUninstalling = marketActionId === uninstallActionId;
              const isCheckingOut = checkoutPluginId === plugin.id;
              const installerPlugin = { ...plugin, installed: isInstalled };

              return (
                <article className="route-card route-stack" key={plugin.id}>
                  <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                    <div className="route-stack" style={{ gap: 6 }}>
                      <div className="route-inline">
                        <span className="route-chip">{plugin.type}</span>
                        {isVerifiedPublisher(plugin) ? <span className="route-chip">Verified</span> : null}
                        {isOwned ? <span className="route-chip">Owned</span> : null}
                      </div>
                      <div>
                        <h3 className="ui-block-title" style={{ fontSize: "1.05rem", marginBottom: 4 }}>{plugin.name}</h3>
                        <p className="route-empty">By {getPublisherName(plugin)}</p>
                      </div>
                    </div>
                    <span className="route-chip">{formatPrice(plugin)}</span>
                  </div>

                  <p className="route-copy" style={{ margin: 0 }}>{plugin.description}</p>

                  <div className="route-inline" style={{ justifyContent: "space-between", marginTop: "auto" }}>
                    <div className="route-inline">
                      <span className="route-chip">{plugin.version || "v1"}</span>
                      <span className="route-chip">{isInstalled ? "Installed" : "Not installed"}</span>
                    </div>

                    <div className="route-inline">
                      <Link className="route-btn route-btn--secondary route-btn--small" href={`/plugins/${encodeURIComponent(plugin.id)}`}>
                        Details
                      </Link>
                      {requiresCheckout ? (
                        <button
                          className="route-btn route-btn--primary route-btn--small disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
                          disabled={isCheckingOut}
                          onClick={() => void handleCheckout(plugin)}
                          type="button"
                        >
                          {isCheckingOut ? "Opening..." : "Buy"}
                        </button>
                      ) : (
                        <PluginInstaller
                          onInstall={(pluginId) => void handleInstall(pluginId)}
                          onUninstall={(pluginId) => void handleUninstall(pluginId)}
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
        )}
      </section>

      <section className="route-grid-2">
        <article className="route-card route-stack">
          <span className="route-label">Library</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>Installed for this account</h2>
          {installedPlugins.length === 0 ? (
            <p className="route-empty">No packages are installed yet. Install a free tool or buy a paid package to start your library.</p>
          ) : (
            <div className="route-inline" style={{ flexWrap: "wrap" }}>
              {installedPlugins.slice(0, 10).map((plugin) => (
                <span className="route-chip" key={plugin.id}>{plugin.name}</span>
              ))}
            </div>
          )}
        </article>

        <article className="route-card route-stack">
          <span className="route-label">Next step</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>Install into a real workflow</h2>
          <p className="route-empty">
            Create a project, then activate packages where the user will actually use them instead of leaving them isolated in account settings.
          </p>
          <div className="route-inline">
            <Link className="route-btn route-btn--primary route-btn--small" href="/workspace?panel=projects&new=1">
              Create Project
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/plugins">
              Browse All Packages
            </Link>
          </div>
        </article>
      </section>
    </div>
  );
}
