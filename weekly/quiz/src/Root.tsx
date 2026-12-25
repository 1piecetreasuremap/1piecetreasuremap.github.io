import React from 'react';
import {Composition} from 'remotion';
import {Quiz} from './Quiz';
const m = ({props}: any) => ({durationInFrames: props.total});
export const Root: React.FC = () => <Composition id="Quiz" component={Quiz} fps={30} width={1080} height={1920} durationInFrames={300} defaultProps={{} as any} calculateMetadata={m as any} />;
