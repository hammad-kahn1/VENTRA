"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { FormActions, TextInput } from "@/components/forms";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { toast } from "@/components/ui/sonner";
import { delay } from "@/lib/api";

import { profileSchema, type ProfileValues } from "../schema";

export function ProfileForm() {
  const { control, handleSubmit, reset, formState } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: { fullName: "Alex Morgan", email: "alex.morgan@ventra.app", jobTitle: "Operations Director" },
  });

  async function onSubmit(values: ProfileValues) {
    await delay(800);
    reset(values);
    toast.success("Profile updated");
  }

  return (
    <Card>
      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <CardHeader>
          <div>
            <CardTitle>My profile</CardTitle>
            <CardDescription>Your name and contact details inside VENTRA.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-5 md:grid-cols-2">
          <TextInput control={control} name="fullName" label="Full name" required autoComplete="name" />
          <TextInput control={control} name="email" label="Email" type="email" required autoComplete="email" />
          <TextInput control={control} name="jobTitle" label="Job title" autoComplete="organization-title" />
        </CardContent>
        <CardFooter className="justify-end">
          <FormActions submitLabel="Save profile" isSubmitting={formState.isSubmitting} submitDisabled={!formState.isDirty} />
        </CardFooter>
      </form>
    </Card>
  );
}
