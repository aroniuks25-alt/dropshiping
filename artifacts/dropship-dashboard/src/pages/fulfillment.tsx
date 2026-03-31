import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { 
  useGetFulfillmentQueue, 
  useGetFulfillmentStats, 
  useFulfillOrder, 
  getGetFulfillmentQueueQueryKey 
} from "@workspace/api-client-react";
import { format } from "date-fns";
import { toast } from "sonner";
import { ExternalLink, ShoppingCart, MapPin, Package, CheckCircle2, SearchX } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Link } from "wouter";

function FulfillmentOrderCard({ order }: { order: any }) {
  const queryClient = useQueryClient();
  const [trackingNumber, setTrackingNumber] = useState("");
  const [trackingCompany, setTrackingCompany] = useState("");
  
  const fulfillMutation = useFulfillOrder({
    mutation: {
      onSuccess: () => {
        toast.success(`Order ${order.order_number} marked as fulfilled`);
        queryClient.invalidateQueries({ queryKey: getGetFulfillmentQueueQueryKey() });
        setTrackingNumber("");
        setTrackingCompany("");
      },
      onError: () => {
        toast.error("Failed to fulfill order");
      }
    }
  });

  const handleFulfill = () => {
    if (!trackingNumber.trim()) {
      toast.error("Tracking number is required");
      return;
    }
    
    fulfillMutation.mutate({
      data: {
        tracking_number: trackingNumber,
        tracking_company: trackingCompany || undefined,
        notify_customer: true,
      }
    });
  };

  return (
    <Card className="flex flex-col">
      <CardHeader className="pb-3 border-b border-border bg-muted/20">
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <Badge variant="outline" className="bg-background">{order.order_number}</Badge>
              <span className="text-sm text-muted-foreground">{format(new Date(order.created_at || new Date()), "MMM d, yyyy")}</span>
            </div>
            <CardTitle className="text-lg">{order.customer_name}</CardTitle>
          </div>
          <div className="text-right">
            <div className="font-bold text-lg">${Number(order.total_amount).toFixed(2)}</div>
            <Badge variant="secondary" className="bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-300 hover:bg-amber-100">Unfulfilled</Badge>
          </div>
        </div>
      </CardHeader>
      
      <CardContent className="flex-1 py-4 space-y-6">
        <div className="flex gap-3 text-sm text-muted-foreground bg-muted/50 p-3 rounded-md">
          <MapPin className="h-5 w-5 shrink-0 text-primary" />
          <div>
            <div className="font-medium text-foreground">{order.customer_name}</div>
            <div>{order.customer_address}</div>
          </div>
        </div>
        
        <div className="space-y-4">
          <h4 className="font-medium text-sm border-b pb-2 flex items-center gap-2">
            <Package className="h-4 w-4" /> 
            Items to Order
          </h4>
          
          {order.items?.map((item: any) => (
            <div key={item.id} className="flex flex-col sm:flex-row gap-3 sm:items-center justify-between bg-background border border-border rounded-md p-3">
              <div>
                <div className="font-medium">{item.product_name}</div>
                <div className="text-sm text-muted-foreground">Qty: {item.quantity} × ${Number(item.unit_price).toFixed(2)}</div>
              </div>
              
              <div>
                {item.supplier_url ? (
                  <Button size="sm" asChild className="gap-2 w-full sm:w-auto">
                    <a href={item.supplier_url} target="_blank" rel="noopener noreferrer">
                      <ShoppingCart className="h-4 w-4" />
                      Order from Supplier
                    </a>
                  </Button>
                ) : (
                  <div className="text-sm text-muted-foreground text-center sm:text-right">
                    <span className="block mb-1">No supplier URL set</span>
                    <Link href={`/products/${item.product_id}`} className="text-primary hover:underline flex items-center justify-center sm:justify-end gap-1">
                      <ExternalLink className="h-3 w-3" />
                      Edit product
                    </Link>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </CardContent>
      
      <CardFooter className="pt-4 border-t border-border bg-muted/10 flex-col sm:flex-row gap-4">
        <div className="flex-1 grid grid-cols-1 sm:grid-cols-2 gap-3 w-full">
          <div className="space-y-1">
            <Label htmlFor={`tracking-${order.id}`} className="text-xs text-muted-foreground font-medium uppercase tracking-wider">Tracking Number</Label>
            <Input 
              id={`tracking-${order.id}`} 
              placeholder="Required" 
              value={trackingNumber} 
              onChange={e => setTrackingNumber(e.target.value)} 
              disabled={fulfillMutation.isPending}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`carrier-${order.id}`} className="text-xs text-muted-foreground font-medium uppercase tracking-wider">Shipping Company</Label>
            <Input 
              id={`carrier-${order.id}`} 
              placeholder="e.g. UPS, FedEx, DHL" 
              value={trackingCompany} 
              onChange={e => setTrackingCompany(e.target.value)} 
              disabled={fulfillMutation.isPending}
            />
          </div>
        </div>
        <div className="w-full sm:w-auto self-end flex">
          <Button 
            className="w-full gap-2" 
            onClick={handleFulfill} 
            disabled={fulfillMutation.isPending || !trackingNumber.trim()}
          >
            <CheckCircle2 className="h-4 w-4" />
            {fulfillMutation.isPending ? "Fulfilling..." : "Mark Fulfilled"}
          </Button>
        </div>
      </CardFooter>
    </Card>
  );
}

export default function Fulfillment() {
  const { data: queue, isLoading: isQueueLoading } = useGetFulfillmentQueue();
  const { data: stats, isLoading: isStatsLoading } = useGetFulfillmentStats();

  return (
    <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-8">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Fulfillment Center</h1>
        <p className="text-muted-foreground mt-2">
          Orders waiting to be placed with your supplier
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Card className="bg-amber-500/10 border-amber-500/20 shadow-none">
          <CardContent className="p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-amber-800 dark:text-amber-300">Awaiting Fulfillment</p>
                <h3 className="text-3xl font-bold text-amber-900 dark:text-amber-100">
                  {isStatsLoading ? "-" : (stats?.unfulfilled || 0)}
                </h3>
              </div>
              <div className="h-12 w-12 rounded-full bg-amber-500/20 flex items-center justify-center">
                <Package className="h-6 w-6 text-amber-600 dark:text-amber-400" />
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card className="bg-green-500/10 border-green-500/20 shadow-none">
          <CardContent className="p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-green-800 dark:text-green-300">Fulfilled</p>
                <h3 className="text-3xl font-bold text-green-900 dark:text-green-100">
                  {isStatsLoading ? "-" : (stats?.fulfilled || 0)}
                </h3>
              </div>
              <div className="h-12 w-12 rounded-full bg-green-500/20 flex items-center justify-center">
                <CheckCircle2 className="h-6 w-6 text-green-600 dark:text-green-400" />
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="space-y-6">
        {isQueueLoading ? (
          <div className="text-center py-12 text-muted-foreground">Loading queue...</div>
        ) : queue && queue.length > 0 ? (
          <div className="grid gap-6">
            {queue.map(order => (
              <FulfillmentOrderCard key={order.id} order={order} />
            ))}
          </div>
        ) : (
          <div className="py-16 flex flex-col items-center justify-center border-2 border-dashed border-border rounded-lg bg-card/50">
            <div className="w-16 h-16 bg-green-100 dark:bg-green-900/30 rounded-full flex items-center justify-center mb-4 text-green-600 dark:text-green-400">
              <CheckCircle2 size={32} />
            </div>
            <h3 className="text-xl font-semibold">All caught up!</h3>
            <p className="text-muted-foreground text-center mt-2 max-w-md">
              No orders waiting for fulfillment right now. Great job keeping your customers happy.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
