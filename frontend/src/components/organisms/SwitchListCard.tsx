import React, { memo } from 'react';
import Switch from '@components/atoms/Switch';
import DividedCard from '@components/molecules/DividedCard';
import ListRow from '@components/molecules/ListRow';

export interface SwitchListItem<K extends string> {
  key: K;
  title: string;
  subtitle?: string;
  value: boolean;
}

export interface SwitchListCardProps<K extends string> {
  title?: string;
  items: SwitchListItem<K>[];
  onToggle: (key: K, value: boolean) => void;
}

/** A card of on/off settings, one per row with dividers — alert and reminder preferences. */
const SwitchListCard = <K extends string>({ title, items, onToggle }: SwitchListCardProps<K>) => (
  <DividedCard title={title}>
    {items.map(({ key, title: rowTitle, subtitle, value }) => (
      <ListRow
        key={key}
        title={rowTitle}
        subtitle={subtitle}
        trailing={
          <Switch value={value} onValueChange={(next) => onToggle(key, next)} accessibilityLabel={rowTitle} />
        }
      />
    ))}
  </DividedCard>
);

export default memo(SwitchListCard) as typeof SwitchListCard;
