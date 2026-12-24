import React from 'react';import {Composition} from 'remotion';import {Tomb,TOMB_LEN} from './Tomb';
export const Root:React.FC=()=><Composition id="tomb" component={Tomb} fps={30} width={1080} height={1920} durationInFrames={TOMB_LEN}/>;
