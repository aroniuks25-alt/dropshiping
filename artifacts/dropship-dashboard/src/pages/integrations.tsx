import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useLocation } from "wouter";
import { 
  useGetShopifySettings, 
  useDisconnectShopify, 
  getGetShopifySettingsQueryKey 
} from "@workspace/api-client-react";
import { format } from "date-fns";
import { toast } from "sonner";
import { 
  Store, CheckCircle2, Unlink, Zap, ShieldCheck, RefreshCw, ArrowRight, Loader2
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

export default function Integrations() {
  const queryClient = useQueryClient();
  const [location] = useLocation();
  const { data: settings, isLoading } = useGetShopifySettings();

  const [shopDomain, setShopDomain] = useState("");
  const [isConnecting, setIsConnecting] = useState(false);

  // Show success toast when redirected back from Shopify OAuth
  useEffect(() => {
    if (location.includes("connected=1") || window.location.search.includes("connected=1")) {
      toast.success("Shopify connected! New orders will now appear automatically.", { duration: 6000 });
      queryClient.invalidateQueries({ queryKey: getGetShopifySettingsQueryKey() });
    }
  }, []);

  const disconnectMutation = useDisconnectShopify({
    mutation: {
      onSuccess: () => {
        toast.success("Shopify disconnected");
        queryClient.invalidateQueries({ queryKey: getGetShopifySettingsQueryKey() });
      },
      onError: () => toast.error("Failed to disconnect"),
    }
  });

  const handleConnect = () => {
    const raw = shopDomain.trim().toLowerCase()
      .replace(/^https?:\/\//, "")
      .replace(/\/.*$/, "")
      .replace(/\.myshopify\.com$/, "");

    if (!raw) {
      toast.error("Please enter your Shopify store name");
      return;
    }

    const shop = `${raw}.myshopify.com`;
    setIsConnecting(true);
    const base = import.meta.env.BASE_URL.replace(/\/$/, "");
    window.location.href = `${base}/api/shopify/oauth/start?shop=${encodeURIComponent(shop)}`;
  };

  const hasApiKey = true; // will show an error from backend if not configured

  return (
    <div className="p-6 md:p-8 max-w-3xl mx-auto space-y-8">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Integrations</h1>
        <p className="text-muted-foreground mt-2">
          Connect your Shopify store — new orders sync automatically
        </p>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-16 text-muted-foreground gap-2">
          <Loader2 className="h-5 w-5 animate-spin" />
          Loading…
        </div>
      ) : settings?.connected ? (
        /* ── Connected State ── */
        <Card className="border-green-200 dark:border-green-800 shadow-sm overflow-hidden">
          <div className="h-1.5 bg-green-500" />
          <CardHeader className="pb-4">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 rounded-xl bg-green-100 dark:bg-green-900/30 flex items-center justify-center text-green-700 font-bold text-2xl border border-green-200 dark:border-green-800">
                  S
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <CardTitle className="text-xl">Shopify</CardTitle>
                    <Badge className="bg-green-100 text-green-700 border-green-200 hover:bg-green-100 dark:bg-green-900/30 dark:text-green-400 gap-1">
                      <span className="w-1.5 h-1.5 rounded-full bg-green-500 animate-pulse inline-block" />
                      Live
                    </Badge>
                  </div>
                  <CardDescription className="mt-0.5">
                    {settings.store_url}
                  </CardDescription>
                </div>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="grid grid-cols-3 gap-4">
              {[
                { icon: Zap, label: "Auto-sync orders", desc: "New orders appear instantly" },
                { icon: ShieldCheck, label: "Secure token", desc: "Encrypted & stored safely" },
                { icon: RefreshCw, label: "Auto fulfillment", desc: "Tracking pushed to Shopify" },
              ].map(({ icon: Icon, label, desc }) => (
                <div key={label} className="rounded-lg border bg-muted/30 p-3 text-center space-y-1">
                  <Icon className="h-5 w-5 mx-auto text-green-600" />
                  <p className="text-xs font-semibold">{label}</p>
                  <p className="text-[11px] text-muted-foreground">{desc}</p>
                </div>
              ))}
            </div>

            <Alert className="bg-green-50 border-green-200 text-green-800 dark:bg-green-900/20 dark:border-green-800 dark:text-green-300">
              <CheckCircle2 className="h-4 w-4 text-green-600 dark:text-green-400" />
              <AlertTitle>Everything is working</AlertTitle>
              <AlertDescription>
                Connected {settings.connected_at ? `on ${format(new Date(settings.connected_at), "PPP")}` : ""}. 
                Orders from your Shopify store automatically appear in the Fulfillment Center.
              </AlertDescription>
            </Alert>

            <div className="flex justify-end pt-1">
              <Button 
                variant="outline" 
                size="sm"
                className="text-destructive border-destructive/30 hover:bg-destructive/10 gap-2"
                onClick={() => disconnectMutation.mutate()}
                disabled={disconnectMutation.isPending}
              >
                <Unlink className="h-3.5 w-3.5" />
                {disconnectMutation.isPending ? "Disconnecting…" : "Disconnect"}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : (
        /* ── Not Connected State ── */
        <div className="space-y-6">
          <Card className="shadow-sm overflow-hidden">
            <div className="h-1.5 bg-gradient-to-r from-primary to-primary/60" />
            <CardHeader className="pb-4">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 rounded-xl bg-muted flex items-center justify-center text-foreground font-bold text-2xl border">
                  S
                </div>
                <div>
                  <CardTitle className="text-xl">Connect Shopify</CardTitle>
                  <CardDescription>One click — no API keys needed</CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="space-y-2">
                <Label htmlFor="shop">Your Shopify store name</Label>
                <div className="flex gap-2">
                  <div className="relative flex-1">
                    <Store className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                    <Input
                      id="shop"
                      className="pl-9"
                      placeholder="yourstore"
                      value={shopDomain}
                      onChange={e => setShopDomain(e.target.value)}
                      onKeyDown={e => e.key === "Enter" && handleConnect()}
                      disabled={isConnecting}
                    />
                  </div>
                  <div className="flex items-center text-sm text-muted-foreground whitespace-nowrap">
                    .myshopify.com
                  </div>
                </div>
                <p className="text-xs text-muted-foreground">
                  Find this in your Shopify admin URL — e.g. <span className="font-mono">mystore</span>.myshopify.com
                </p>
              </div>

              <Button 
                className="w-full gap-2" 
                size="lg"
                onClick={handleConnect}
                disabled={isConnecting || !shopDomain.trim()}
              >
                {isConnecting ? (
                  <><Loader2 className="h-4 w-4 animate-spin" />Redirecting to Shopify…</>
                ) : (
                  <>Install on Shopify <ArrowRight className="h-4 w-4" /></>
                )}
              </Button>

              <div className="grid grid-cols-3 gap-3 pt-1">
                {[
                  { icon: Zap, label: "Instant order sync" },
                  { icon: ShieldCheck, label: "Secure OAuth" },
                  { icon: RefreshCw, label: "Auto fulfillment" },
                ].map(({ icon: Icon, label }) => (
                  <div key={label} className="flex flex-col items-center gap-1.5 rounded-lg border bg-muted/30 p-3 text-center">
                    <Icon className="h-4 w-4 text-primary" />
                    <p className="text-xs text-muted-foreground font-medium">{label}</p>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* Setup instructions */}
          <Card className="border-amber-200 dark:border-amber-800/50 bg-amber-50/50 dark:bg-amber-900/10">
            <CardContent className="pt-5 pb-5">
              <p className="font-semibold text-sm text-amber-800 dark:text-amber-300 mb-3">
                One-time setup required (5 minutes)
              </p>
              <ol className="space-y-2 text-sm text-amber-700 dark:text-amber-400">
                <li className="flex gap-2">
                  <span className="font-bold shrink-0">1.</span>
                  Go to <a href="https://partners.shopify.com" target="_blank" rel="noopener noreferrer" className="underline font-medium">partners.shopify.com</a> and create a free account
                </li>
                <li className="flex gap-2">
                  <span className="font-bold shrink-0">2.</span>
                  Click <strong>Apps → Create app → Create app manually</strong>
                </li>
                <li className="flex gap-2">
                  <span className="font-bold shrink-0">3.</span>
                  Copy your <strong>Client ID</strong> → add it as secret <code className="bg-amber-100 dark:bg-amber-900/40 px-1 rounded">SHOPIFY_API_KEY</code>
                </li>
                <li className="flex gap-2">
                  <span className="font-bold shrink-0">4.</span>
                  Copy your <strong>Client Secret</strong> → add it as secret <code className="bg-amber-100 dark:bg-amber-900/40 px-1 rounded">SHOPIFY_API_SECRET</code>
                </li>
                <li className="flex gap-2">
                  <span className="font-bold shrink-0">5.</span>
                  In the app settings, add this as an <strong>Allowed redirection URL</strong>:<br />
                  <code className="bg-amber-100 dark:bg-amber-900/40 px-1 rounded text-xs break-all">
                    {window.location.origin}/api/shopify/oauth/callback
                  </code>
                </li>
              </ol>
              <p className="text-xs text-amber-600/80 dark:text-amber-500/70 mt-3">
                After that, every Shopify store connects with just one click — no more manual tokens.
              </p>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
