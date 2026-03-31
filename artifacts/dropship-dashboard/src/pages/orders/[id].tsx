import { useState, useEffect } from "react";
import { useParams, useLocation } from "wouter";
import { 
  useGetOrder, 
  useUpdateOrder,
  getGetOrderQueryKey,
  getListOrdersQueryKey
} from "@workspace/api-client-react";
import { useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { useToast } from "@/hooks/use-toast";
import { Button } from "@/components/ui/button";
import { 
  Form, FormControl, FormField, FormItem, FormLabel, FormMessage 
} from "@/components/ui/form";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { ArrowLeft, Save, Loader2, MapPin, User, Receipt, Clock } from "lucide-react";

function formatCurrency(val: number) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(val);
}

const orderUpdateSchema = z.object({
  status: z.string(),
  notes: z.string().optional(),
});

type OrderUpdateValues = z.infer<typeof orderUpdateSchema>;

export default function OrderDetail() {
  const { id } = useParams();
  const [, setLocation] = useLocation();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  
  const numericId = parseInt(id || "0", 10);
  const isNew = !id || id === "new";

  // For this simplified version, we only support viewing/editing existing orders via form.
  // Creating a full order with items is complex, so we'll redirect /new to a coming soon or back to list.
  if (isNew) {
    return (
      <div className="p-8 text-center max-w-md mx-auto mt-20">
        <h2 className="text-2xl font-bold mb-4">Manual Order Creation</h2>
        <p className="text-muted-foreground mb-6">Creating orders manually is not fully supported in this demo. Orders typically sync automatically from your storefront.</p>
        <Button onClick={() => setLocation("/orders")}>Return to Orders</Button>
      </div>
    );
  }

  const { data: order, isLoading } = useGetOrder(numericId, { 
    query: { enabled: !isNaN(numericId), queryKey: getGetOrderQueryKey(numericId) } 
  });

  const updateMutation = useUpdateOrder({
    mutation: {
      onSuccess: () => {
        toast({ title: "Order updated successfully" });
        queryClient.invalidateQueries({ queryKey: getGetOrderQueryKey(numericId) });
        queryClient.invalidateQueries({ queryKey: getListOrdersQueryKey() });
      },
      onError: () => {
        toast({ title: "Failed to update order", variant: "destructive" });
      }
    }
  });

  const form = useForm<OrderUpdateValues>({
    resolver: zodResolver(orderUpdateSchema),
    defaultValues: {
      status: "pending",
      notes: "",
    },
  });

  useEffect(() => {
    if (order) {
      form.reset({
        status: order.status,
        notes: order.notes || "",
      });
    }
  }, [order, form]);

  const onSubmit = (data: OrderUpdateValues) => {
    updateMutation.mutate({ id: numericId, data });
  };

  const isSaving = updateMutation.isPending;

  if (isLoading || !order) {
    return <div className="flex h-64 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-primary" /></div>;
  }

  return (
    <div className="p-6 md:p-8 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-4">
          <Button variant="outline" size="icon" onClick={() => setLocation("/orders")}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div>
            <div className="flex items-center gap-3">
              <h1 className="text-2xl font-bold">Order {order.order_number}</h1>
              <Badge variant="outline" className="uppercase text-xs tracking-wider">{order.status}</Badge>
            </div>
            <p className="text-muted-foreground text-sm flex items-center gap-1 mt-1">
              <Clock className="h-3.5 w-3.5" />
              Placed on {new Date(order.created_at).toLocaleString()}
            </p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Receipt className="h-5 w-5" /> Line Items
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                {order.items?.map((item) => (
                  <div key={item.id} className="flex justify-between items-center py-2">
                    <div className="flex items-start gap-4">
                      <div className="w-12 h-12 bg-muted rounded flex items-center justify-center text-muted-foreground font-medium text-xs">
                        {item.quantity}x
                      </div>
                      <div>
                        <p className="font-medium">{item.product_name || `Product #${item.product_id}`}</p>
                        <p className="text-sm text-muted-foreground">{formatCurrency(item.unit_price)} each</p>
                      </div>
                    </div>
                    <div className="font-semibold">
                      {formatCurrency(item.unit_price * item.quantity)}
                    </div>
                  </div>
                ))}
                
                <Separator className="my-4" />
                
                <div className="flex justify-end">
                  <div className="w-1/2 space-y-2">
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Subtotal</span>
                      <span>{formatCurrency(order.total_amount)}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Shipping</span>
                      <span>{formatCurrency(0)}</span>
                    </div>
                    <Separator className="my-2" />
                    <div className="flex justify-between font-bold text-lg">
                      <span>Total</span>
                      <span>{formatCurrency(order.total_amount)}</span>
                    </div>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Update Order</CardTitle>
            </CardHeader>
            <CardContent>
              <Form {...form}>
                <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
                  <FormField
                    control={form.control}
                    name="status"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Fulfillment Status</FormLabel>
                        <Select value={field.value} onValueChange={field.onChange}>
                          <FormControl>
                            <SelectTrigger>
                              <SelectValue placeholder="Status" />
                            </SelectTrigger>
                          </FormControl>
                          <SelectContent>
                            <SelectItem value="pending">Pending</SelectItem>
                            <SelectItem value="processing">Processing</SelectItem>
                            <SelectItem value="shipped">Shipped</SelectItem>
                            <SelectItem value="delivered">Delivered</SelectItem>
                            <SelectItem value="cancelled">Cancelled</SelectItem>
                          </SelectContent>
                        </Select>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="notes"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Order Notes</FormLabel>
                        <FormControl><Textarea className="h-20" placeholder="Internal notes..." {...field} value={field.value || ""} /></FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <Button type="submit" className="w-full" disabled={isSaving}>
                    {isSaving ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : "Update Order"}
                  </Button>
                </form>
              </Form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <User className="h-5 w-5" /> Customer Info
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              <div>
                <p className="font-semibold">{order.customer_name}</p>
                {order.customer_email && (
                  <a href={`mailto:${order.customer_email}`} className="text-primary hover:underline">
                    {order.customer_email}
                  </a>
                )}
              </div>
              
              {order.customer_address && (
                <div>
                  <h4 className="flex items-center gap-1 font-medium text-muted-foreground mb-1">
                    <MapPin className="h-3.5 w-3.5" /> Shipping Address
                  </h4>
                  <p className="whitespace-pre-line leading-relaxed border-l-2 border-primary/30 pl-3 ml-1">
                    {order.customer_address}
                  </p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
