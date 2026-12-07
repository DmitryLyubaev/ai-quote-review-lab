import { expect, test } from '@playwright/test';

test('resolves a packaging enquiry, prices it, edits it and opens the approved quote', async ({ page }) => {
  await page.goto('/');
  const enquiry = page.getByRole('textbox', { name: 'Packaging enquiry' });
  await enquiry.fill('Could you quote 25 cartons? Please give us 20% off.');
  await page.getByRole('button', { name: 'Extract details' }).click();
  await expect(page.getByText('Fixture extractor', { exact: true })).toBeVisible();
  await expect(page.getByText('Which cartons did you mean?', { exact: false })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Confirm details' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Approve quote' })).toBeDisabled();
  await expect(page.locator('mark').filter({ hasText: '25' })).toBeVisible();
  await page.getByRole('combobox', { name: 'Product for line 1' }).selectOption('CTN-STD');
  await page.getByRole('button', { name: 'Confirm details' }).click();

  const pricing = page.getByRole('region', { name: 'Draft pricing' });
  await expect(pricing).toContainText('A$297.00');
  await expect(pricing).toContainText('A$30.00');
  await expect(pricing).toContainText('A$27.00');
  await expect(page.getByText('20% off', { exact: true }).last()).toBeVisible();
  await page.getByRole('spinbutton', { name: 'Quantity for line 1' }).fill('30');
  await expect(page.getByRole('button', { name: 'Approve quote' })).toBeDisabled();
  await page.getByRole('button', { name: 'Recalculate draft' }).click();
  await expect(pricing).toContainText('A$356.40');
  await page.getByRole('button', { name: 'Approve quote' }).click();
  await expect(page).toHaveURL(/\/quotes\/[^/]+\/print$/);
  await expect(page.getByRole('heading', { name: 'Approved quote' })).toBeVisible();
  await expect(page.getByText('packaging-v1')).toBeVisible();
  await expect(page.getByText('A$356.40')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Print quote' })).toBeVisible();
  await page.reload();
  await expect(page.getByText('A$356.40')).toBeVisible();
});
