/**
 * Test setup. Icons load font files at run time, which tests cannot do, so
 * each icon is replaced by a plain element that keeps the icon name.
 */
jest.mock('@expo/vector-icons/Ionicons', () => {
  // require() inside: Jest runs mock factories before the file's imports.
  /* eslint-disable @typescript-eslint/no-require-imports */
  const React = require('react');
  const { Text } = require('react-native');
  /* eslint-enable @typescript-eslint/no-require-imports */
  const Icon = ({ name }: { name: string }) => React.createElement(Text, { testID: `icon-${name}` }, null);
  return { __esModule: true, default: Icon };
});
