import type { Customer } from "./types";

export const demoCustomers: Customer[] = [
  { id: "c1", name: "Northwind Traders", contact: "Maria Anders", email: "maria@northwind.example", phone: "+1 206 555 0101", city: "Seattle", segment: "Enterprise", balance: 42_180, status: "Active", since: "2021-03-14" },
  { id: "c2", name: "Contoso Ltd", contact: "Daniel Okafor", email: "daniel@contoso.example", phone: "+1 425 555 0142", city: "Redmond", segment: "Enterprise", balance: 12_400, status: "Active", since: "2020-07-02" },
  { id: "c3", name: "Fabrikam Inc", contact: "Priya Raman", email: "priya@fabrikam.example", phone: "+1 312 555 0177", city: "Chicago", segment: "Mid-market", balance: 32_115, status: "Active", since: "2022-01-19" },
  { id: "c4", name: "Adventure Works", contact: "Tom Kowalski", email: "tom@adventure.example", phone: "+1 303 555 0119", city: "Denver", segment: "Mid-market", balance: 4_380, status: "Active", since: "2023-05-08" },
  { id: "c5", name: "Litware Partners", contact: "Aiko Tanaka", email: "aiko@litware.example", phone: "+1 415 555 0163", city: "San Francisco", segment: "Small business", balance: 0, status: "Active", since: "2023-11-27" },
  { id: "c6", name: "Tailspin Supply", contact: "Omar Haddad", email: "omar@tailspin.example", phone: "+1 214 555 0188", city: "Dallas", segment: "Small business", balance: 0, status: "Inactive", since: "2019-09-30" },
  { id: "c7", name: "Proseware Group", contact: "Lena Fischer", email: "lena@proseware.example", phone: "+1 617 555 0134", city: "Boston", segment: "Mid-market", balance: 9_870, status: "Active", since: "2022-08-16" },
  { id: "c8", name: "Wide World Importers", contact: "Carlos Mendes", email: "carlos@wwi.example", phone: "+1 305 555 0156", city: "Miami", segment: "Enterprise", balance: 21_300, status: "Active", since: "2021-12-01" },
  { id: "c9", name: "Blue Yonder Freight", contact: "Grace Liu", email: "grace@blueyonder.example", phone: "+1 503 555 0129", city: "Portland", segment: "Mid-market", balance: 6_420, status: "Active", since: "2024-02-11" },
  { id: "c10", name: "Coho Builders", contact: "Sam Patel", email: "sam@coho.example", phone: "+1 602 555 0193", city: "Phoenix", segment: "Small business", balance: 15_780, status: "Active", since: "2024-06-24" },
  { id: "c11", name: "Alpine Ski House", contact: "Nora Berg", email: "nora@alpine.example", phone: "+1 801 555 0172", city: "Salt Lake City", segment: "Small business", balance: 3_240, status: "Inactive", since: "2020-10-05" },
  { id: "c12", name: "Trey Research", contact: "Ethan Brooks", email: "ethan@trey.example", phone: "+1 919 555 0115", city: "Raleigh", segment: "Mid-market", balance: 11_060, status: "Active", since: "2023-03-29" },
];
