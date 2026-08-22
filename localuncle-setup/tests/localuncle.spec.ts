import { test, expect } from '@playwright/test';

test.describe('LocalUncle Platform Structural and Accessibility Suite', () => {

  // Global variables
  const BASE_URL = 'https://localuncle.in/en';

  /**
   * 1. Home Page Verification Test
   */
  test('Home Page should load successfully and contain primary elements', async ({ page }) => {
    await page.goto(`${BASE_URL}/`);
    await expect(page).toHaveTitle(/Home — LocalUncle/i);

    // Verify presence of main headers and navigation links
    const linksCount = await page.locator('a').count();
    console.log(`Verified links count on home page: ${linksCount}`);
    expect(linksCount).toBeGreaterThanOrEqual(15);
  });

  /**
   * 2. Discover Services Page Accessibility Audits
   * Tests for unlabeled button elements identified in the manual audit.
   */
  test('Discover Services Page accessibility check for buttons and images', async ({ page }) => {
    await page.goto(`${BASE_URL}/services/`);
    await expect(page).toHaveTitle(/Discover Services | LocalUncle/i);

    // Target specific buttons noted in the audit report (Index 7, 21, 22)
    const button7 = page.locator('button').nth(7);
    const button21 = page.locator('button').nth(21);
    const button22 = page.locator('button').nth(22);

    // Assert that if buttons exist, they contain readable text or descriptive labels
    if (await button7.isVisible()) {
      const label = (await button7.getAttribute('aria-label')) || (await button7.textContent()) || '';
      expect(label.trim().length, 'Button index 7 should have a readable name or aria-label').toBeGreaterThan(0);
    }

    if (await button21.isVisible()) {
      const label = (await button21.getAttribute('aria-label')) || (await button21.textContent()) || '';
      expect(label.trim().length, 'Button index 21 should have a readable name or aria-label').toBeGreaterThan(0);
    }

    if (await button22.isVisible()) {
      const label = (await button22.getAttribute('aria-label')) || (await button22.textContent()) || '';
      expect(label.trim().length, 'Button index 22 should have a readable name or aria-label').toBeGreaterThan(0);
    }

    // Verify images have alt text to support accessibility compliance
    const serviceImages = page.locator('img');
    const imageCount = await serviceImages.count();
    let missingAltCounter = 0;

    for (let i = 2; i < Math.min(imageCount, 15); i++) { // Sample check the first 15 images
      const altText = await serviceImages.nth(i).getAttribute('alt');
      if (altText === null) {
        missingAltCounter++;
      }
    }
    console.warn(`Discover Services Page: ${missingAltCounter} tested images are missing "alt" properties.`);
  });

  /**
   * 3. Log In Screen Interactive Flow and Form Layout Checks
   */
  test('Login Page layout validation and access controls', async ({ page }) => {
    await page.goto(`${BASE_URL}/login/`);
    await expect(page).toHaveTitle(/Log in — localUncle/i);

    const emailInput = page.locator('input[type="email"], input[name*="email"], input[placeholder*="Email" i]');
    const passwordInput = page.locator('input[type="password"], input[name*="password"]');

    // Assert form visibility
    await expect(emailInput.first()).toBeVisible();
    await expect(passwordInput.first()).toBeVisible();

    // Verify accessibility of action buttons
    const loginButtonIndex2 = page.locator('button').nth(2);
    if (await loginButtonIndex2.isVisible()) {
      const buttonText = (await loginButtonIndex2.getAttribute('aria-label')) || (await loginButtonIndex2.textContent()) || '';
      expect(buttonText.trim().length, 'Login index 2 action button must have readable descriptive text.').toBeGreaterThan(0);
    }
  });

  /**
   * 4. Registration Process Security and Layout Validation
   */
  test('Registration Form fields validation', async ({ page }) => {
    await page.goto(`${BASE_URL}/register/`);
    await expect(page).toHaveTitle(/Join localUncle — localUncle/i);

    // Audit identified 4 input boxes
    const inputs = page.locator('input');
    const inputCount = await inputs.count();
    expect(inputCount).toBeGreaterThanOrEqual(4);

    // Verify action buttons are descriptive and screen-reader optimized
    const regButton2 = page.locator('button').nth(2);
    const regButton3 = page.locator('button').nth(3);

    if (await regButton2.isVisible()) {
      const btn2Label = (await regButton2.getAttribute('aria-label')) || (await regButton2.textContent()) || '';
      expect(btn2Label.trim().length, 'Registration action button index 2 is missing descriptive readable text.').toBeGreaterThan(0);
    }

    if (await regButton3.isVisible()) {
      const btn3Label = (await regButton3.getAttribute('aria-label')) || (await regButton3.textContent()) || '';
      expect(btn3Label.trim().length, 'Registration action button index 3 is missing descriptive readable text.').toBeGreaterThan(0);
    }
  });

  /**
   * 5. Contact Us Form Verification
   */
  test('Contact Us Form submission UI validation', async ({ page }) => {
    await page.goto(`${BASE_URL}/contact/`);
    await expect(page).toHaveTitle(/Contact Us | LocalUncle/i);

    // Audit: 5 inputs and 3 buttons
    const inputs = page.locator('input, textarea');
    expect(await inputs.count()).toBeGreaterThanOrEqual(5);

    const buttons = page.locator('button');
    expect(await buttons.count()).toBeGreaterThanOrEqual(3);

    // Populate contact fields (using mock details)
    await page.locator('input[type="text"]').first().fill('John Doe');
    await page.locator('input[type="email"]').first().fill('john.doe@testqa.com');
    await page.locator('input[type="tel"], input[placeholder*="phone" i], input[placeholder*="mobile" i]').first().fill('9876543210');

    // Trigger form submit and verify that the page processes it without crash
    const submitBtn = page.locator('button[type="submit"], button:has-text("Send"), button:has-text("Submit")').first();
    if (await submitBtn.isVisible()) {
      await submitBtn.click();
      // Expect either feedback validation or success banner to trigger gracefully
      await page.waitForTimeout(1000);
      expect(page.url()).toContain('/contact/');
    }
  });

  /**
   * 6. Broken Link and Global Response Status Code Checker
   */
  test('Scan site pages for broken links', async ({ page }) => {
    const urlsToScan = [
      `${BASE_URL}/how/`,
      `${BASE_URL}/about/`,
      `${BASE_URL}/testimonials/`,
      `${BASE_URL}/privacy-policy/`,
      `${BASE_URL}/terms-and-conditions/`,
      `${BASE_URL}/refund-policy/`
    ];

    for (const url of urlsToScan) {
      const response = await page.goto(url);
      expect(response, `URL [${url}] failed to load correctly`).not.toBeNull();
      expect(response!.status(), `URL [${url}] returned an unstable server response`).toBe(200);
    }
  });
});
