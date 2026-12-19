import type { ComingSoonFeature } from '@/config/features';

interface ComingSoonCopy {
  title: string;
  message: string;
  /** What the feature will do, shown as a short checklist. */
  highlights?: string[];
  /** What the user can do meanwhile. */
  tip?: string;
}

/** The "coming soon" sheet shown for features that are not ready yet. */
export const comingSoonStrings: {
  badge: string;
  highlightsTitle: string;
  footnote: string;
  dismiss: string;
  features: Record<ComingSoonFeature, ComingSoonCopy>;
} = {
  badge: 'Coming soon',
  highlightsTitle: 'What to expect',
  footnote: 'We’re putting the finishing touches on it. It will show up here in an update.',
  dismiss: 'Got it',

  features: {
    budgets: {
      title: 'Budgets are on the way',
      message: 'Set a monthly limit for each category and get a heads-up before you overspend.',
      highlights: ['A monthly limit per category', 'Alerts when you’re close to a limit', 'Your progress on Home'],
    },
    savings: {
      title: 'Savings goals are on the way',
      message: 'Put money aside for what matters to you and watch every goal grow.',
      highlights: ['Goals with a target and a date', 'Track how much you’ve saved', 'See how close you are at a glance'],
    },
    salary: {
      title: 'Salary setup is on the way',
      message: 'Tell Masroofy when you get paid and plan your month around it.',
      highlights: ['Your salary and payday', 'A reminder before payday', 'Plan the months ahead'],
    },
    insights: {
      title: 'Insights are on the way',
      message: 'Monthly reports that show where your money goes.',
      highlights: ['Spending by category', 'This month compared with last month', 'Spot trends early'],
    },
    markets: {
      title: 'Markets are on the way',
      message: 'Follow Egyptian stocks and gold prices without leaving Masroofy.',
      highlights: ['EGX stocks and the index', 'Gold prices by karat', 'Price history charts'],
    },
    receipts: {
      title: 'Receipt scanning is on the way',
      message: 'Snap or upload a receipt and Masroofy fills in the expense for you.',
      highlights: ['Scan or upload a receipt', 'Store, date and total read for you', 'Attach it to a transaction'],
      tip: 'For now, add the expense with Add Transaction or Voice Entry.',
    },
    editTransaction: {
      title: 'Editing is on the way',
      message: 'Soon you’ll be able to change the amount, category, date or note of a saved transaction.',
    },
    deleteTransaction: {
      title: 'Deleting is on the way',
      message: 'Soon you’ll be able to remove a transaction you added by mistake.',
    },
    reminders: {
      title: 'Reminders are on the way',
      message: 'Never miss a bill or a payday again.',
      highlights: ['Bill and payment reminders', 'A heads-up before payday', 'Notifications on your phone'],
    },
    accounts: {
      title: 'Accounts are on the way',
      message: 'Manage your bank accounts, cards and cash in one place.',
      highlights: ['All your accounts together', 'Balances at a glance', 'Add or rename an account'],
    },
    settings: {
      title: 'Settings are on the way',
      message: 'Make Masroofy yours: language, currency, notifications and more.',
    },
    profile: {
      title: 'Your profile is on the way',
      message: 'See and update your name, email and password.',
    },
  },
};
