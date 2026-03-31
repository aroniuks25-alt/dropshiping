import { useState, useEffect } from "react";
import { useParams, useLocation } from "wouter";
import { 
  useGetProduct, 
  useCreateProduct, 
  useUpdateProduct, 
  useListSuppliers,
  getGetProductQueryKey,
  getListProductsQueryKey
} from "@workspace/api-client-react";
import { useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { useToast } from "@/hooks/use-toast";
import { Button } from "@/components/ui/button";
import { 
  Form, FormControl, FormDescription, FormField, FormItem, FormLabel, FormMessage 
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ArrowLeft, Save, Loader2, ExternalLink, Wand2, Link2 } from "lucide-react";

const productSchema = z.object({
  name: z.string().min(2, "Name is required"),
  sku: z.string().min(2, "SKU is required"),
  description: z.string().optional(),
  cost_price: z.coerce.number().min(0),
  sell_price: z.coerce.number().min(0),
  stock_quantity: z.coerce.number().min(0),
  status: z.string().default("active"),
  supplier_id: z.coerce.number().optional().or(z.literal(0).transform(() => undefined)),
  supplier_url: z.string().optional(),
});

type ProductFormValues = z.infer<typeof productSchema>;

interface PrefillResult {
  name: string;
  description: string;
  cost_price: number;
  sell_price: number;
  sku: string;
  supplier_url: string;
}

export default function ProductDetail() {
  const { id } = useParams();
  const [, setLocation] = useLocation();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  
  const isNew = !id || id === "new";
  const numericId = parseInt(id || "0", 10);

  const [importUrl, setImportUrl] = useState("");
  const [isFetching, setIsFetching] = useState(false);
  const [prefillDone, setPrefillDone] = useState(false);

  const { data: product, isLoading: isProductLoading } = useGetProduct(numericId, { 
    query: { enabled: !isNew && !isNaN(numericId), queryKey: getGetProductQueryKey(numericId) } 
  });
  
  const { data: suppliers } = useListSuppliers();

  const createMutation = useCreateProduct({
    mutation: {
      onSuccess: () => {
        toast({ title: "Product created successfully" });
        queryClient.invalidateQueries({ queryKey: getListProductsQueryKey() });
        setLocation("/products");
      },
      onError: () => {
        toast({ title: "Failed to create product", variant: "destructive" });
      }
    }
  });

  const updateMutation = useUpdateProduct({
    mutation: {
      onSuccess: () => {
        toast({ title: "Product updated successfully" });
        queryClient.invalidateQueries({ queryKey: getGetProductQueryKey(numericId) });
        queryClient.invalidateQueries({ queryKey: getListProductsQueryKey() });
        setLocation("/products");
      },
      onError: () => {
        toast({ title: "Failed to update product", variant: "destructive" });
      }
    }
  });

  const form = useForm<ProductFormValues>({
    resolver: zodResolver(productSchema),
    defaultValues: {
      name: "",
      sku: "",
      description: "",
      cost_price: 0,
      sell_price: 0,
      stock_quantity: 0,
      status: "active",
      supplier_id: undefined,
      supplier_url: "",
    },
  });

  useEffect(() => {
    if (product && !isNew) {
      form.reset({
        name: product.name,
        sku: product.sku,
        description: product.description || "",
        cost_price: product.cost_price,
        sell_price: product.sell_price,
        stock_quantity: product.stock_quantity,
        status: product.status,
        supplier_id: product.supplier_id,
        supplier_url: product.supplier_url || "",
      });
    }
  }, [product, isNew, form]);

  const handleFetchFromUrl = async () => {
    if (!importUrl.trim()) return;
    setIsFetching(true);
    try {
      const apiBase = import.meta.env.BASE_URL.replace(/\/$/, "");
      const res = await fetch(`${apiBase}/api/products/prefill?url=${encodeURIComponent(importUrl.trim())}`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to fetch product details");
      }
      const data: PrefillResult = await res.json();
      form.reset({
        name: data.name,
        sku: data.sku,
        description: data.description,
        cost_price: data.cost_price,
        sell_price: data.sell_price,
        stock_quantity: 0,
        status: "active",
        supplier_id: undefined,
        supplier_url: data.supplier_url,
      });
      setPrefillDone(true);
      toast({ title: "Product details imported!", description: "Review and adjust before saving." });
    } catch (err: unknown) {
      toast({
        title: "Could not import product",
        description: err instanceof Error ? err.message : "Try a direct product page URL.",
        variant: "destructive",
      });
    } finally {
      setIsFetching(false);
    }
  };

  const onSubmit = (data: ProductFormValues) => {
    if (isNew) {
      createMutation.mutate({ data });
    } else {
      updateMutation.mutate({ id: numericId, data });
    }
  };

  const isSaving = createMutation.isPending || updateMutation.isPending;

  if (!isNew && isProductLoading) {
    return <div className="flex h-64 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-primary" /></div>;
  }

  return (
    <div className="p-6 md:p-8 max-w-4xl mx-auto space-y-6">
      <div className="flex items-center gap-4 mb-6">
        <Button variant="outline" size="icon" onClick={() => setLocation("/products")}>
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <div>
          <h1 className="text-2xl font-bold">{isNew ? "New Product" : "Edit Product"}</h1>
          {!isNew && <p className="text-muted-foreground text-sm">{product?.sku}</p>}
        </div>
      </div>

      {/* URL Import card — only shown for new products */}
      {isNew && (
        <Card className="border-primary/30 bg-primary/5">
          <CardHeader className="pb-3">
            <CardTitle className="text-base flex items-center gap-2">
              <Wand2 className="h-4 w-4 text-primary" />
              Import from Supplier URL
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-muted-foreground mb-3">
              Paste an AliExpress, Amazon, or any product page link — we'll fill in the name, description, and pricing automatically.
            </p>
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Link2 className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <Input
                  className="pl-9"
                  placeholder="https://www.aliexpress.com/item/..."
                  value={importUrl}
                  onChange={e => setImportUrl(e.target.value)}
                  onKeyDown={e => e.key === "Enter" && handleFetchFromUrl()}
                  disabled={isFetching}
                />
              </div>
              <Button onClick={handleFetchFromUrl} disabled={isFetching || !importUrl.trim()}>
                {isFetching ? (
                  <><Loader2 className="mr-2 h-4 w-4 animate-spin" />Fetching…</>
                ) : (
                  <><Wand2 className="mr-2 h-4 w-4" />Fetch Details</>
                )}
              </Button>
            </div>
            {prefillDone && (
              <p className="text-xs text-green-600 mt-2 font-medium">
                Details imported — review the form below and adjust prices before saving.
              </p>
            )}
          </CardContent>
        </Card>
      )}

      <Form {...form}>
        <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="md:col-span-2 space-y-6">
              <Card>
                <CardHeader>
                  <CardTitle>General Information</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <FormField
                    control={form.control}
                    name="name"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Product Name</FormLabel>
                        <FormControl><Input {...field} /></FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <div className="grid grid-cols-2 gap-4">
                    <FormField
                      control={form.control}
                      name="sku"
                      render={({ field }) => (
                        <FormItem>
                          <FormLabel>SKU</FormLabel>
                          <FormControl><Input {...field} /></FormControl>
                          <FormMessage />
                        </FormItem>
                      )}
                    />
                    <FormField
                      control={form.control}
                      name="supplier_id"
                      render={({ field }) => (
                        <FormItem>
                          <FormLabel>Supplier</FormLabel>
                          <Select 
                            value={field.value ? String(field.value) : "0"} 
                            onValueChange={(val) => field.onChange(val === "0" ? undefined : parseInt(val))}
                          >
                            <FormControl>
                              <SelectTrigger>
                                <SelectValue placeholder="Select supplier" />
                              </SelectTrigger>
                            </FormControl>
                            <SelectContent>
                              <SelectItem value="0">None</SelectItem>
                              {suppliers?.map(s => (
                                <SelectItem key={s.id} value={String(s.id)}>{s.name}</SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                          <FormMessage />
                        </FormItem>
                      )}
                    />
                  </div>
                  <FormField
                    control={form.control}
                    name="description"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Description</FormLabel>
                        <FormControl><Textarea className="h-32" {...field} value={field.value || ""} /></FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="supplier_url"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Supplier URL</FormLabel>
                        <div className="flex gap-2">
                          <FormControl>
                            <Input placeholder="https://aliexpress.com/item/..." {...field} value={field.value || ""} />
                          </FormControl>
                          {field.value && (
                            <Button 
                              type="button" 
                              variant="outline" 
                              size="icon" 
                              onClick={() => window.open(field.value, '_blank')}
                              title="Open supplier URL"
                            >
                              <ExternalLink className="h-4 w-4" />
                            </Button>
                          )}
                        </div>
                        <FormDescription>AliExpress or Amazon product link for ordering</FormDescription>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                </CardContent>
              </Card>
            </div>

            <div className="space-y-6">
              <Card>
                <CardHeader>
                  <CardTitle>Pricing & Inventory</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <FormField
                    control={form.control}
                    name="sell_price"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Selling Price ($)</FormLabel>
                        <FormControl><Input type="number" step="0.01" {...field} /></FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="cost_price"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Cost Price ($)</FormLabel>
                        <FormControl><Input type="number" step="0.01" {...field} /></FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="stock_quantity"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Stock Quantity</FormLabel>
                        <FormControl><Input type="number" {...field} /></FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="status"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Status</FormLabel>
                        <Select value={field.value} onValueChange={field.onChange}>
                          <FormControl>
                            <SelectTrigger>
                              <SelectValue placeholder="Status" />
                            </SelectTrigger>
                          </FormControl>
                          <SelectContent>
                            <SelectItem value="active">Active</SelectItem>
                            <SelectItem value="inactive">Inactive</SelectItem>
                            <SelectItem value="out_of_stock">Out of Stock</SelectItem>
                          </SelectContent>
                        </Select>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                </CardContent>
              </Card>

              <Button type="submit" className="w-full" size="lg" disabled={isSaving}>
                {isSaving ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Save className="mr-2 h-4 w-4" />}
                {isNew ? "Create Product" : "Save Changes"}
              </Button>
            </div>
          </div>
        </form>
      </Form>
    </div>
  );
}
