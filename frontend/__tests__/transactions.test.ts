import { strings } from '@/strings';
import { TransactionDraft } from '@/types/transaction';
import { formatCurrency, formatSignedCurrency } from '@/utils/formatters';
import { parseTransactionDraft, toDraftErrors } from '@/utils/transactions';

const { form, saved } = strings.transactions;
const TODAY = '2026-12-04';

const draft = (changes: Partial<TransactionDraft> = {}): TransactionDraft => ({
  amount: '850',
  title: 'Carrefour',
  category: 'groceries',
  date: '4 Dec 2026',
  accountId: 'cash',
  note: '',
  ...changes,
});

describe('money formatting', () => {
  it('prints EGP amounts', () => {
    expect(formatCurrency(24550)).toBe('EGP 24,550');
    expect(formatSignedCurrency(1200)).toBe('+ EGP 1,200');
  });

  it('puts the minus in front of the currency, the same way everywhere', () => {
    expect(formatCurrency(-850)).toBe('− EGP 850');
    expect(formatSignedCurrency(-850)).toBe('− EGP 850');
  });
});

describe('transaction form limits', () => {
  it('accepts values at the server limits', () => {
    const result = parseTransactionDraft(
      draft({ amount: '999999999999.99', title: 't'.repeat(120), note: 'n'.repeat(1000) }),
      'expense',
      true,
      TODAY,
    );
    expect('input' in result).toBe(true);
  });

  it('stops a title, note or amount the server would reject, with its own message', () => {
    const result = parseTransactionDraft(
      draft({ amount: '1000000000000', title: 't'.repeat(121), note: 'n'.repeat(1001) }),
      'expense',
      true,
      TODAY,
    );
    expect('errors' in result && result.errors).toEqual(
      expect.objectContaining({
        amount: form.validation.amountTooLarge,
        title: form.validation.tooLong(120),
        note: form.validation.tooLong(1000),
      }),
    );
  });

  it('keeps the "required" text for a missing amount', () => {
    const result = parseTransactionDraft(draft({ amount: '' }), 'income', true, TODAY);
    expect('errors' in result && result.errors.amount).toBe(form.income.amountError);
  });
});

describe('server field errors on the transaction form', () => {
  it('shows a note error on the note field instead of failing the save', () => {
    expect(toDraftErrors([{ field: 'note', code: 'Size' }], 'expense')).toEqual({
      note: form.validation.tooLong(1000),
    });
  });

  it('tells "too long / too large" apart from "required"', () => {
    expect(toDraftErrors([{ field: 'title', code: 'Size' }], 'expense')).toEqual({
      title: form.validation.tooLong(120),
    });
    expect(toDraftErrors([{ field: 'title', code: 'NotBlank' }], 'expense')).toEqual({
      title: form.expense.titleError,
    });
    expect(toDraftErrors([{ field: 'amount', code: 'Digits' }], 'expense')).toEqual({
      amount: form.validation.amountTooLarge,
    });
  });

  it('still fails the save for a field the form does not have', () => {
    expect(toDraftErrors([{ field: 'clientRequestId', code: 'NotNull' }], 'expense')).toBeNull();
  });
});

describe('saved screen copy', () => {
  it('does not repeat the type when the title already says it', () => {
    const text = saved.expense.onceMessage('EGP 120', 'Office expense');
    expect(text).not.toMatch(/expense expense/);
    expect(saved.expense.description('Office expense', 'December')).not.toMatch(/expense expense/);
  });
});
